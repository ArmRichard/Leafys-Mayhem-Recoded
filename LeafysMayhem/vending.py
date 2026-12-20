from __future__ import annotations

import argparse
import json
from pathlib import Path

import unrealsdk
from unrealsdk.hooks import Type

from mods_base import command, hook

from .utils import has_location, log, send_location_check

# Discovery step for "custom item in vending machines". No vendor hook path is
# verified, and an unknown hook path stops the whole mod loading, so this only
# inspects the live game: which vendor classes/instances exist, and which
# properties and functions on them look related to stock and purchasing.
_KEYWORDS = ("vend", "purchase", "buy", "sell", "stock", "inventory", "itempool", "shop", "price")


def _matches(name: str) -> bool:
    low = name.lower()
    return any(k in low for k in _KEYWORDS)


def _member_names(cls, kind: str) -> list[str]:
    """Names of properties or functions on a class (and its parents)."""
    out: list[str] = []
    getters = {
        "props": ("_properties", "_fields"),
        # _fields() yields every member (properties and functions) on pyunrealsdk
        "funcs": ("_fields", "_methods", "_functions", "_children"),
    }[kind]
    for getter in getters:
        fn = getattr(cls, getter, None)
        if fn is None:
            continue
        try:
            for item in fn():
                name = getattr(item, "Name", None) or str(item)
                out.append(str(name))
            if out:
                break
        except Exception:
            continue
    if kind == "funcs":
        props = set(_member_names(cls, "props"))
        out = [n for n in out if n not in props]
    return out


@command(description="Log vending machine classes, instances and related properties/functions")
def ap_vend_probe(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    report: dict = {"classes": {}, "instances": []}

    seen_classes: dict[str, object] = {}

    # Instances of anything vendor-like: scan all live objects of Actor.
    try:
        actors = list(unrealsdk.find_all("Actor", exact=False))
    except Exception as e:
        log(f"<vend> couldn't enumerate actors: {e!r}")
        return

    for obj in actors:
        try:
            cname = str(obj.Class.Name)
        except Exception:
            continue
        if "vend" not in cname.lower():
            continue
        report["instances"].append(str(obj)[:200])
        seen_classes.setdefault(cname, obj.Class)

    log(f"<vend> {len(report['instances'])} vendor-like actor(s), classes: {sorted(seen_classes)}")
    for cname, cls in seen_classes.items():
        props = [n for n in _member_names(cls, "props") if _matches(n)]
        funcs = [n for n in _member_names(cls, "funcs") if _matches(n)]
        report["classes"][cname] = {"properties": props, "functions": funcs}
        log(f"<vend> {cname}: properties={props}")
        log(f"<vend> {cname}: functions={funcs}")

    path = Path(__file__).parent / "vend_probe.json"
    try:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"<vend> wrote {path}")
    except Exception as e:
        log(f"<vend> couldn't write {path}: {e!r}")


def _short(value, limit: int = 200) -> str:
    try:
        return str(value)[:limit]
    except Exception:
        return "<unprintable>"


@command(description="Dump the shop component, its stock and all functions of the first live vending machine")
def ap_vend_shop(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    machine = None
    for obj in unrealsdk.find_all("VendingMachine", exact=False):
        if "Default__" not in str(obj):
            machine = obj
            break
    if machine is None:
        log("<vend> no live vending machine loaded")
        return

    report: dict = {"machine": _short(machine)}
    try:
        comp = machine.InventoryShopComponent
    except Exception as e:
        log(f"<vend> couldn't read InventoryShopComponent: {e!r}")
        return
    report["component"] = _short(comp)
    report["component_class"] = _short(comp.Class)

    props: dict[str, str] = {}
    for prop in comp.Class._properties():
        try:
            props[str(prop.Name)] = _short(comp._get_field(prop), 400)
        except Exception as e:
            props[str(prop.Name)] = f"<unreadable: {e!r}>"
    report["properties"] = props

    report["functions"] = _member_names(comp.Class, "funcs")
    report["machine_functions"] = _member_names(machine.Class, "funcs")

    log(f"<vend> component: {report['component']}")
    for k, v in props.items():
        log(f"<vend>   {k} = {v[:120]}")
    log(f"<vend> component functions: {report['functions']}")

    path = Path(__file__).parent / "vend_shop.json"
    try:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"<vend> wrote {path}")
    except Exception as e:
        log(f"<vend> couldn't write {path}: {e!r}")


# ---- Purchase hook ------------------------------------------------------------
# K2_OnBoughtSomething on VendingMachine is verified (it registered and fired in
# game). args carry Type (EVendingMachineBuyType) and InventoryActor (the item
# bought). For now a check is "bought anything from machine X"; a placeholder
# item can replace that trigger later by testing args.InventoryActor.
_sent_machines: set[str] = set()


def _machine_check_name(obj) -> str:
    """'Vending: /Game/Maps/Zone_1/Intro/Intro_Dynamic:BP_VendingMachine_Ammo_0'"""
    text = str(obj)
    path = text[text.index("'") + 1 : text.rindex("'")] if "'" in text else text
    package = path.split(".", 1)[0]
    leaf = path.rsplit(".", 1)[-1]
    return f"Vending: {package}:{leaf}"


@hook("/Script/OakGame.VendingMachine:K2_OnBoughtSomething", Type.POST)
def _on_vending_bought(obj, args, ret, func) -> None:
    try:
        name = _machine_check_name(obj)
        item = getattr(args, "InventoryActor", None)
        log(f"<vend> bought {_short(item, 120)} from {name}")
        if name in _sent_machines:
            return
        if send_location_check(name):
            _sent_machines.add(name)
    except Exception as e:
        log(f"<vend> purchase hook error: {e!r}")
