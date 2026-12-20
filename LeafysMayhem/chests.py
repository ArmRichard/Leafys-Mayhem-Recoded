from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import unrealsdk
from mods_base import command

from .utils import log

# Discovery step for chest checks. The serial number database only lists chest
# loot definitions, not the chest actors or an "opened" event, so this looks at
# the live game: which chest-like actor classes exist in the loaded map, what
# their open/use/loot functions are called, and what each chest instance is
# named (the in-code name a check would use). Nothing is hooked or changed.
_CLASS_WORDS = ("chest", "lootable", "mimic", "treasure")
_FUNC_WORDS = ("open", "use", "loot", "interact", "state", "unlock", "spawn", "complete")
_MAX_INSTANCES = 120


def _members(cls, getters) -> list[str]:
    for getter in getters:
        fn = getattr(cls, getter, None)
        if fn is None:
            continue
        try:
            names = [str(getattr(m, "Name", m)) for m in fn()]
            if names:
                return names
        except Exception:
            continue
    return []


def _short(obj) -> str:
    text = str(obj)
    if "'" in text:
        text = text[text.index("'") + 1 : text.rindex("'")]
    return text


@command(description="List chest-like actors in the loaded map: classes, open/use functions and instance names")
def ap_chest_probe(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    classes: Counter[str] = Counter()
    class_objs: dict[str, object] = {}
    instances: list[str] = []
    try:
        actors = list(unrealsdk.find_all("Actor", False))
    except Exception as e:
        log(f"<chest> couldn't enumerate actors: {e!r}")
        return

    for obj in actors:
        text = str(obj)
        if "Default__" in text:
            continue
        try:
            cname = str(obj.Class.Name)
        except Exception:
            continue
        low = cname.lower()
        if not any(w in low for w in _CLASS_WORDS):
            continue
        classes[cname] += 1
        class_objs.setdefault(cname, obj.Class)
        if len(instances) < _MAX_INSTANCES:
            instances.append(_short(obj))

    log(f"<chest> {sum(classes.values())} chest-like actor(s), {len(classes)} class(es)")
    report: dict = {"classes": {}, "instances": instances}
    for cname, count in classes.most_common():
        props = _members(class_objs[cname], ("_properties",))
        funcs = [n for n in _members(class_objs[cname], ("_fields", "_properties")) if n not in props]
        funcs = [n for n in funcs if any(w in n.lower() for w in _FUNC_WORDS)]
        report["classes"][cname] = {"count": count, "functions": funcs}
        log(f"<chest>   {cname} x{count}: functions={funcs[:14]}")
    for name in instances[:25]:
        log(f"<chest>   e.g. {name}")

    path = Path(__file__).parent / "chest_probe.json"
    try:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"<chest> wrote {path}")
    except Exception as e:
        log(f"<chest> couldn't write {path}: {e!r}")


# ---- Lootable component probe -------------------------------------------------
# From Lootables.zip: chests are BPIO_Lootable_*_C actors (parents
# BPIO_Lootable_RedChest_Daffodil_C -> BPIO_Lootable_Daffodil_C -> BPIO_Lootable_C)
# and the opening is done by an OakLootableComponent on each one, which also has
# a LootablePersistenceData (probably the saved "already opened" flag) and a
# MimicSpawnerComponent. The parent blueprints that hold the open events weren't
# in the zip, so this reads them from the running game: the component's
# functions and properties, and the state-like fields of one real chest.
_STATE_WORDS = ("persist", "open", "state", "loot", "used", "interact", "opened", "mimic")


def _first_live(find_name: str, text_filter: str = ""):
    for obj in unrealsdk.find_all(find_name, False):
        text = str(obj)
        if "Default__" in text:
            continue
        if text_filter and text_filter not in text:
            continue
        return obj
    return None


def _props_with_values(obj, words=_STATE_WORDS) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        props = list(obj.Class._properties())
    except Exception as e:
        return {"<error>": repr(e)}
    for prop in props:
        name = str(prop.Name)
        if not any(w in name.lower() for w in words):
            continue
        try:
            out[name] = str(obj._get_field(prop))[:240]
        except Exception as e:
            out[name] = f"<unreadable: {e!r}>"
    return out


@command(description="Read the lootable component and one chest's open/persistence fields (for the chest hook)")
def ap_chest_component(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    report: dict = {}

    chest = _first_live("Actor", "BPIO_Lootable")
    if chest is None:
        log("<chest> no BPIO_Lootable actor loaded here - stand in a map with chests")
    else:
        report["chest"] = _short(chest)
        props = _props_with_values(chest)
        report["chest_properties"] = props
        log(f"<chest> chest {_short(chest)}")
        for k, v in props.items():
            log(f"<chest>   {k} = {v[:120]}")
        funcs = [n for n in _members(chest.Class, ("_fields", "_properties"))
                 if n not in _members(chest.Class, ("_properties",))]
        funcs = [n for n in funcs if any(w in n.lower() for w in _FUNC_WORDS + ("chest", "mimic"))]
        report["chest_functions"] = funcs
        log(f"<chest> chest functions: {funcs[:30]}")

    comp = _first_live("OakLootableComponent")
    if comp is None:
        log("<chest> no OakLootableComponent found")
    else:
        report["component"] = _short(comp)
        cprops = _props_with_values(comp, _STATE_WORDS + ("response", "delay", "feedback", "audio"))
        report["component_properties"] = cprops
        log(f"<chest> component {_short(comp)}")
        for k, v in cprops.items():
            log(f"<chest>   {k} = {v[:120]}")
        cprops_all = _members(comp.Class, ("_properties",))
        cfuncs = [n for n in _members(comp.Class, ("_fields", "_properties")) if n not in cprops_all]
        report["component_functions"] = cfuncs
        log(f"<chest> component functions: {cfuncs[:40]}")

    path = Path(__file__).parent / "chest_component.json"
    try:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"<chest> wrote {path}")
    except Exception as e:
        log(f"<chest> couldn't write {path}: {e!r}")
