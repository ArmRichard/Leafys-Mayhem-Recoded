from __future__ import annotations

import argparse
import copy
import json
import uuid
from collections import Counter
from pathlib import Path

import unrealsdk
from mods_base import ENGINE, command

from .images import load_image
from .utils import log

# Discovery step for "show where the checks are on the map". Nothing is
# changed: this reports which POI types the live ZoneMapData already contains
# for the current map, so we know which check types the game's own map already
# marks and which have no marker at all. UNTESTED in-game: the find_all class
# name is the one the map-entry POI code already uses (ZoneMapData_Base_C).


def _short(obj) -> str:
    text = str(obj)
    if "'" in text:
        text = text[text.index("'") + 1 : text.rindex("'")]
    return text.rsplit(".", 1)[-1]


@command(description="List the POI types and counts in the loaded map data (what the in-game map already marks)")
def ap_map_probe(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    try:
        world = str(ENGINE.GameViewport.World)
    except Exception:
        world = "<unknown>"

    types: Counter[str] = Counter()
    samples: dict[str, str] = {}
    fields: list[str] = []
    zone_maps = 0
    try:
        for zone_map in unrealsdk.find_all("ZoneMapData_Base_C", False):
            zone_maps += 1
            for poi in zone_map.ZoneMapPOIList:
                kind = _short(poi.PointOfInterestType)
                types[kind] += 1
                samples.setdefault(kind, str(poi.PointOfInterestObjectName))
                if not fields:
                    try:
                        fields = [p.Name for p in poi._properties()]
                    except Exception:
                        pass
    except Exception as e:
        log(f"<map> couldn't read ZoneMapData: {e!r}")
        return

    log(f"<map> {world}: {zone_maps} ZoneMapData object(s), {sum(types.values())} POIs, {len(types)} types")
    for kind, count in types.most_common():
        log(f"<map>   {kind}: {count}  e.g. {samples[kind]}")
    if fields:
        log(f"<map> POI fields: {fields}")

    path = Path(__file__).parent / "map_probe.json"
    try:
        path.write_text(
            json.dumps({"world": world, "types": types, "samples": samples, "fields": fields}, indent=2),
            encoding="utf-8",
        )
        log(f"<map> wrote {path}")
    except Exception as e:
        log(f"<map> couldn't write {path}: {e!r}")


# ---- One-marker test ----------------------------------------------------------
# Adds ONE POI to the live ZoneMapPOIList at the player's position, copying an
# existing POI of the chosen type (so its icon is the game's own), then you open
# the map and look. Every step logs what it did, because how to construct and
# append a POI struct from Python is unverified. ap_map_test_remove undoes it.
_added: list[tuple[object, int]] = []  # (zone_map, index)


def _player_location():
    pawn = ENGINE.GameViewport.GameInstance.LocalPlayers[0].PlayerController.Pawn
    loc = pawn.K2_GetActorLocation()
    return loc.X, loc.Y, loc.Z


def _new_poi(template):
    """Try a few ways to make an independent copy of the template POI struct."""
    for label, make in (
        ("copy.copy", lambda: __import__("copy").copy(template)),
        ("copy.deepcopy", lambda: __import__("copy").deepcopy(template)),
        ("make_struct", lambda: unrealsdk.make_struct(str(template._type.Name))),
    ):
        try:
            poi = make()
            log(f"<map> made a POI copy via {label}")
            return poi
        except Exception as e:
            log(f"<map> {label} failed: {e!r}")
    return None


@command(description="Add one test marker at your position to the map (optionally a POI type name to copy)")
def ap_map_test_poi(args: argparse.Namespace) -> None:
    want = (getattr(args, "kind", None) or "").lower()
    target = None
    template = None
    for zone_map in unrealsdk.find_all("ZoneMapData_Base_C", False):
        for poi in zone_map.ZoneMapPOIList:
            if not want or want in _short(poi.PointOfInterestType).lower():
                target, template = zone_map, poi
                break
        if template is not None:
            break
    if template is None:
        log(f"<map> no POI found to copy (kind filter {want!r}) - run ap_map_probe for the type names")
        return

    try:
        x, y, z = _player_location()
    except Exception as e:
        log(f"<map> couldn't read your position: {e!r}")
        return

    poi = _new_poi(template)
    if poi is None:
        log("<map> couldn't construct a POI - the runtime-edit route doesn't work this way")
        return

    try:
        poi.PointOfInterestTransform.Translation.X = x
        poi.PointOfInterestTransform.Translation.Y = y
        poi.PointOfInterestTransform.Translation.Z = z
        poi.PointOfInterestObjectName = "AP_TEST_MARKER"
    except Exception as e:
        log(f"<map> couldn't set the position: {e!r}")
        return

    try:
        before = len(target.ZoneMapPOIList)
        target.ZoneMapPOIList.append(poi)
        after = len(target.ZoneMapPOIList)
        _added.append((target, after - 1))
        log(f"<map> added a {_short(template.PointOfInterestType)} marker at ({x:.0f}, {y:.0f}, {z:.0f}); "
            f"list {before} -> {after}. Open the map and look for it.")
    except Exception as e:
        log(f"<map> couldn't append to ZoneMapPOIList: {e!r}")


ap_map_test_poi.add_argument("kind", nargs="?", default=None, help="part of a POI type name to copy, e.g. VendingMachine")


@command(description="Remove the test marker added by ap_map_test_poi or ap_map_image")
def ap_map_test_remove(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    if not _added:
        log("<map> no test marker to remove")
        return
    zone_map, index = _added.pop()
    try:
        zone_map.ZoneMapPOIList.pop(index)
        log(f"<map> removed test marker (index {index})")
    except Exception as e:
        log(f"<map> couldn't remove it: {e!r}")


# ---- The mod's own image as a map icon ---------------------------------------
# The map draws every POI with the POISprite of its ZoneMapPOITypeData. A POI
# type is a normal data asset, so a copy of one can be made at runtime: copy a
# type the current map already uses, point POISprite at the imported PNG, then
# put that copy on a marker. UNTESTED in-game: construct_object and setting
# POISprite are the parts to check in the log.
def _icon_base_type():
    """A POI type the current map uses and that has an icon.

    Prefer a vending/ordinary type: a copied fast-travel type would also copy
    its station flags (cleared later, but a plain base is safer).
    """
    fallback = None
    for zone_map in unrealsdk.find_all("ZoneMapData_Base_C", False):
        for poi in zone_map.ZoneMapPOIList:
            try:
                kind = poi.PointOfInterestType
                if kind is None or kind.POISprite is None:
                    continue
            except Exception:
                continue
            name = _short(kind).lower()
            if any(word in name for word in ("fasttravel", "leveltravel", "vehicle", "player")):
                if fallback is None:
                    fallback = kind
                continue
            return kind
    return fallback


def _make_icon_type(texture, base, label: str):
    """Copy a POI type and set the imported texture as its map icon."""
    name = f"AP_MapIcon_{label}_{uuid.uuid4().hex[:6]}"
    try:
        outer = unrealsdk.find_object("Package", "/Engine/Transient")
    except Exception:
        outer = ENGINE.GameViewport.World
    try:
        icon_type = unrealsdk.construct_object(
            base.Class, outer, name, flags=0xC3, template_obj=base  # public, transient, root set
        )
    except Exception as e:
        log(f"<map image> couldn't create a POI type: {e!r}")
        return None
    try:
        icon_type.POISprite = texture
        sprite = icon_type.POISprite
        if sprite is None or str(sprite) != str(texture):
            log(f"<map image> POISprite didn't take the image (it is {sprite}) - the field may be a soft reference")
            return None
    except Exception as e:
        log(f"<map image> couldn't set POISprite: {e!r}")
        return None
    # Clear the fields that could hide the marker or make it act like a station.
    for field, value in (
        ("bShowInZoneMap", True),
        ("bShowInMiniMap", True),
        ("bDisplayInFastTravelList", False),
    ):
        try:
            setattr(icon_type, field, value)
        except Exception:
            pass
    log(f"<map image> made map asset {name} from {_short(base)}")
    return icon_type


def load_map_icon(image_name: str | None = None):
    """Load the PNG and return a POI type that uses it as the map icon."""
    loaded = load_image(image_name)
    if loaded is None:
        return None
    texture, path = loaded
    base = _icon_base_type()
    if base is None:
        log("<map image> no POI type in this map - open the map once first")
        return None
    return _make_icon_type(texture, base, path.stem)


def _current_zone_map():
    """The loaded ZoneMapData that belongs to the current map, else the biggest."""
    try:
        token = _short(ENGINE.GameViewport.World).split("_")[0].lower()
    except Exception:
        token = ""
    best = None
    best_match = False
    best_count = -1
    for zone_map in unrealsdk.find_all("ZoneMapData_Base_C", False):
        count = 0
        match = False
        try:
            for poi in zone_map.ZoneMapPOIList:
                count += 1
                prefix = str(poi.PointOfInterestObjectName).split(":", 1)[0].lower()
                if token and prefix.startswith(token):
                    match = True
        except Exception:
            continue
        if match and not best_match:
            best, best_match, best_count = zone_map, True, count
        elif not best_match and count > best_count:
            best, best_count = zone_map, count
    return best


def _add_icon_marker(icon_type, label: str) -> bool:
    target = _current_zone_map()
    template = None
    if target is not None:
        for poi in target.ZoneMapPOIList:
            if poi.PointOfInterestType is not None:
                template = poi
                break
    if template is None:
        log("<map image> no ZoneMapData POIs in this map - open the map once first")
        return False

    try:
        x, y, z = _player_location()
    except Exception as e:
        log(f"<map image> couldn't read your position: {e!r}")
        return False

    try:
        # Copy a real entry so hidden fields (the FOD texel coords, for example)
        # stay valid; make_struct would zero them and the marker could be hidden.
        poi = copy.copy(template)
    except Exception as e:
        log(f"<map image> couldn't copy the template POI: {e!r}")
        return False

    try:
        poi.PointOfInterestObjectName = label
        poi.PointOfInterestType = icon_type
        poi.PointOfInterestTransform.Translation.X = x
        poi.PointOfInterestTransform.Translation.Y = y
        poi.PointOfInterestTransform.Translation.Z = z
        poi.PointOfInterestTransform.Scale3D.X = 1.0
        poi.PointOfInterestTransform.Scale3D.Y = 1.0
        poi.PointOfInterestTransform.Scale3D.Z = 1.0
        poi.PointOfInterestTransform.Rotation.X = 0.0
        poi.PointOfInterestTransform.Rotation.Y = 0.0
        poi.PointOfInterestTransform.Rotation.Z = 0.0
        poi.PointOfInterestTransform.Rotation.W = 1.0
    except Exception as e:
        log(f"<map image> couldn't fill the POI struct: {e!r}")
        return False

    try:
        target.ZoneMapPOIList.append(poi)
        _added.append((target, len(target.ZoneMapPOIList) - 1))
        log(f"<map image> added a marker at ({x:.0f}, {y:.0f}, {z:.0f}); open the map and look")
        return True
    except Exception as e:
        log(f"<map image> couldn't add the marker: {e!r}")
        return False


@command(description="Load a PNG from the mod folder and show it as a map icon (default vending_icon.png)")
def ap_map_image(args: argparse.Namespace) -> None:
    icon_type = load_map_icon(getattr(args, "file", None))
    if icon_type is None:
        log("<map image> the image isn't on the map - run ap_image_test for the import details")
        return
    _add_icon_marker(icon_type, "AP_MAP_IMAGE")
    log("<map image> ap_map_test_remove takes the marker off again")


ap_map_image.add_argument("file", nargs="?", default=None, help="PNG file name in the mod folder")


# ---- Challenge category map icons --------------------------------------------
# Your ZoneMapData files only hold transport / vending / service POIs, so the
# bottle caps and shrine pieces on the map must come from somewhere else. The
# earlier snapshot showed OakChallengeCategoryData objects with LevelActorIcon,
# LevelActorMapIconActive and LevelActorMapIconComplete fields (all None on the
# Miscellaneous category). Hypothesis: categories that have those icons set get
# their challenge actors drawn on the map; the Lucky Dice category doesn't.
# This logs every category's icon fields so that can be checked.
_ICON_FIELDS = ("LevelActorIcon", "LevelActorMapIconActive", "LevelActorMapIconComplete",
                "ScaleformMapIconActive", "ScaleformMapIconComplete", "CategoryName")


@command(description="Log every challenge category's map icon fields (why dice have no map marker)")
def ap_map_categories(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    rows = []
    try:
        cats = [c for c in unrealsdk.find_all("OakChallengeCategoryData", False) if "Default__" not in str(c)]
    except Exception as e:
        log(f"<map> couldn't enumerate challenge categories: {e!r}")
        return

    for cat in cats:
        row = {"object": _short(cat)}
        for field in _ICON_FIELDS:
            try:
                value = getattr(cat, field)
                row[field] = "None" if value is None else str(value)[:160]
            except Exception as e:
                row[field] = f"<unreadable: {e!r}>"
        rows.append(row)
        has_icon = any(row.get(f) not in ("None", "''", None) for f in _ICON_FIELDS[:3])
        log(f"<map> {row['object']}: name={row.get('CategoryName')} map icon set={has_icon}")

    log(f"<map> {len(rows)} challenge categories")
    path = Path(__file__).parent / "map_categories.json"
    try:
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        log(f"<map> wrote {path}")
    except Exception as e:
        log(f"<map> couldn't write {path}: {e!r}")


# ---- Dice vs marble comparison -----------------------------------------------
# BP_CategoryData_GoldenDice HAS map icons set (see map_categories.json), same as
# marbles/pages/shrine pieces, yet dice don't show on the map. So the difference
# is elsewhere: either the dice challenges point at a different category, or the
# dice actors / challenge objects differ from the marble ones in some flag. This
# lists category/icon/map/display-like properties side by side for one challenge
# class and one level actor of each kind.
_CMP_KEYS = ("categor", "icon", "map", "display", "show", "track", "hidden", "visible", "discover", "poi")
_KINDS = {"dice": "GoldenDice", "marble": "LostMarble"}


def _interesting(obj) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        props = list(obj.Class._properties())
    except Exception as e:
        return {"<error>": repr(e)}
    for prop in props:
        name = str(prop.Name)
        if not any(k in name.lower() for k in _CMP_KEYS):
            continue
        try:
            out[name] = str(obj._get_field(prop))[:200]
        except Exception as e:
            out[name] = f"<unreadable: {e!r}>"
    return out


@command(description="Compare a dice challenge and level actor with a marble one (why dice have no map marker)")
def ap_map_compare(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    from mods_base import get_pc

    report: dict = {}

    # 1) challenge class default objects, taken from the live challenge cache
    seen: dict[str, object] = {}
    try:
        cache = list(get_pc().ChallengeProvider.ChallengesComponent.LocalChallengeDataCache)
    except Exception as e:
        log(f"<cmp> couldn't read the challenge cache: {e!r}")
        cache = []
    for entry in cache:
        try:
            cls = entry.ChallengeState.ChallengeClass
            text = str(cls)
        except Exception:
            continue
        for kind, token in _KINDS.items():
            if token in text and kind not in seen:
                seen[kind] = cls
    for kind, cls in seen.items():
        try:
            cdo = cls.ClassDefaultObject
        except Exception as e:
            log(f"<cmp> {kind}: no default object: {e!r}")
            continue
        props = _interesting(cdo)
        report[f"challenge_{kind}"] = {"class": _short(cls), "properties": props}
        log(f"<cmp> challenge {kind} ({_short(cls)}):")
        for k, v in props.items():
            log(f"<cmp>     {k} = {v[:110]}")

    # 2) live level actors in the current map
    for kind, token in (("dice", "IO_Challenge_GoldenDice"), ("marble", "IO_Challenge_LostMarble")):
        actor = None
        try:
            for obj in unrealsdk.find_all("Actor", False):
                text = str(obj)
                if token in text and "Default__" not in text:
                    actor = obj
                    break
        except Exception as e:
            log(f"<cmp> couldn't scan actors: {e!r}")
            break
        if actor is None:
            log(f"<cmp> no {kind} actor loaded in this map")
            continue
        props = _interesting(actor)
        report[f"actor_{kind}"] = {"object": str(actor)[:200], "properties": props}
        log(f"<cmp> actor {kind} ({_short(actor)}):")
        for k, v in props.items():
            log(f"<cmp>     {k} = {v[:110]}")

    path = Path(__file__).parent / "map_compare.json"
    try:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"<cmp> wrote {path}")
    except Exception as e:
        log(f"<cmp> couldn't write {path}: {e!r}")


# ---- Per-item comparison -------------------------------------------------------
# The first comparison sampled the META challenges, not the individual dice and
# marbles. This picks one per-item challenge of each kind from the live cache
# and prints its category, its live ChallengeState (is it active / known?), and
# the OakMissionIcon component of a loaded level actor of each kind.
_ITEM_PICK = {
    "dice": lambda t: "TRACKEDINTERACTION_GOLDENDICE_" in t.upper(),
    "marble": lambda t: "LOSTMARBLE" in t.upper() and "META" not in t.upper(),
}


def _all_props(obj, limit: int = 40) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        props = list(obj.Class._properties())
    except Exception as e:
        return {"<error>": repr(e)}
    for prop in props:
        name = str(prop.Name)
        if name.startswith(("bCan", "bNet", "bReplic", "Primary", "Component", "Asset", "bIsEditor",
                            "bAuto", "bEditable", "CreationMethod", "UCS", "OnComponent", "Archetype")):
            continue
        try:
            out[name] = str(obj._get_field(prop))[:200]
        except Exception as e:
            out[name] = f"<unreadable: {e!r}>"
        if len(out) >= limit:
            break
    return out


@command(description="Compare one per-item dice and marble challenge: category, live state and map icon component")
def ap_map_compare2(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    from mods_base import get_pc

    report: dict = {}
    try:
        cache = list(get_pc().ChallengeProvider.ChallengesComponent.LocalChallengeDataCache)
    except Exception as e:
        log(f"<cmp2> couldn't read the challenge cache: {e!r}")
        return

    picked: dict[str, tuple[object, object]] = {}
    for entry in cache:
        try:
            cls = entry.ChallengeState.ChallengeClass
            text = str(cls)
        except Exception:
            continue
        for kind, test in _ITEM_PICK.items():
            if kind not in picked and test(text):
                picked[kind] = (cls, entry)

    for kind in _ITEM_PICK:
        if kind not in picked:
            log(f"<cmp2> no per-item {kind} challenge found in the cache")
            continue
        cls, entry = picked[kind]
        row: dict = {"class": _short(cls), "state": str(entry.ChallengeState)[:900]}
        try:
            row["category"] = str(cls.ClassDefaultObject.ChallengeCategoryData)[:200]
        except Exception as e:
            row["category"] = f"<unreadable: {e!r}>"
        report[f"challenge_{kind}"] = row
        log(f"<cmp2> {kind} challenge {row['class']}")
        log(f"<cmp2>     category = {row['category'][:120]}")
        log(f"<cmp2>     state = {row['state'][:400]}")

    for kind, token in (("dice", "IO_Challenge_GoldenDice"), ("marble", "IO_Challenge_LostMarble")):
        actor = None
        try:
            for obj in unrealsdk.find_all("Actor", False):
                text = str(obj)
                if token in text and "Default__" not in text:
                    actor = obj
                    break
        except Exception as e:
            log(f"<cmp2> couldn't scan actors: {e!r}")
            break
        if actor is None:
            log(f"<cmp2> no {kind} actor loaded in this map")
            continue
        try:
            icon = actor.OakMissionIcon
            props = _all_props(icon)
        except Exception as e:
            props = {"<error>": repr(e)}
        report[f"icon_{kind}"] = {"actor": str(actor)[:200], "OakMissionIcon": props}
        log(f"<cmp2> {kind} actor {_short(actor)} OakMissionIcon:")
        for k, v in props.items():
            log(f"<cmp2>     {k} = {v[:110]}")

    path = Path(__file__).parent / "map_compare2.json"
    try:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"<cmp2> wrote {path}")
    except Exception as e:
        log(f"<cmp2> couldn't write {path}: {e!r}")


# ---- Enable map icons on categories that have none ------------------------------
# Copies the five icon fields from a template category (default: GoldenDice) onto
# target categories, so the game's own map code may start drawing their actors.
# ap_map_icon <target>   - one category, matched by part of its object name
# ap_map_icon_all        - every category with no icon, except quest/mission ones
# ap_map_icon_reset      - restore everything changed
# UNTESTED. Most categories are stat challenges with no world actors, so a
# visible change is only expected for ones that own level actors (RedChests...).
_ICON_COPY = ("LevelActorIcon", "LevelActorMapIconActive", "LevelActorMapIconComplete",
              "ScaleformMapIconActive", "ScaleformMapIconComplete")
_SKIP_WORDS = ("mission", "quest")
_icon_backup: dict[str, dict[str, object]] = {}


def _categories() -> list:
    return [c for c in unrealsdk.find_all("OakChallengeCategoryData", False) if "Default__" not in str(c)]


def _has_icon(cat) -> bool:
    try:
        return cat.LevelActorMapIconActive is not None
    except Exception:
        return False


def _template(name: str):
    for cat in _categories():
        if name.lower() in _short(cat).lower() and _has_icon(cat):
            return cat
    return None


def _apply(target, template) -> bool:
    key = _short(target)
    saved = _icon_backup.setdefault(key, {})
    try:
        for field in _ICON_COPY:
            saved.setdefault(field, getattr(target, field))
            setattr(target, field, getattr(template, field))
        return True
    except Exception as e:
        log(f"<icon> couldn't change {key}: {e!r}")
        return False


@command(description="Give one challenge category the map icons of another (target name part, optional template)")
def ap_map_icon(args: argparse.Namespace) -> None:
    template = _template(args.template)
    if template is None:
        log(f"<icon> no category with icons matches template {args.template!r}")
        return
    hits = [c for c in _categories() if args.target.lower() in _short(c).lower()]
    if not hits:
        log(f"<icon> no category matches {args.target!r}")
        return
    for cat in hits:
        ok = _apply(cat, template)
        log(f"<icon> {_short(cat)}: {'icons copied from ' + _short(template) if ok else 'failed'}")
    log("<icon> open the map and look; ap_map_icon_reset undoes this")


ap_map_icon.add_argument("target", help="part of the category object name, e.g. RedChests")
ap_map_icon.add_argument("template", nargs="?", default="GoldenDice", help="category to copy icons from")


@command(description="Give every icon-less challenge category (except quests/missions) a map icon")
def ap_map_icon_all(args: argparse.Namespace) -> None:
    template = _template(args.template)
    if template is None:
        log(f"<icon> no category with icons matches template {args.template!r}")
        return
    changed, skipped = [], []
    for cat in _categories():
        name = _short(cat)
        if _has_icon(cat):
            continue
        if any(w in name.lower() for w in _SKIP_WORDS):
            skipped.append(name)
            continue
        if _apply(cat, template):
            changed.append(name)
    log(f"<icon> {len(changed)} categories changed: {changed}")
    log(f"<icon> skipped as quest/mission: {skipped}")
    log("<icon> open the map and look; ap_map_icon_reset undoes this")


ap_map_icon_all.add_argument("template", nargs="?", default="GoldenDice", help="category to copy icons from")


@command(description="Undo ap_map_icon / ap_map_icon_all")
def ap_map_icon_reset(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    if not _icon_backup:
        log("<icon> nothing to reset")
        return
    by_name = {_short(c): c for c in _categories()}
    for name, saved in list(_icon_backup.items()):
        cat = by_name.get(name)
        if cat is None:
            continue
        try:
            for field, value in saved.items():
                setattr(cat, field, value)
        except Exception as e:
            log(f"<icon> couldn't restore {name}: {e!r}")
    log(f"<icon> restored {len(_icon_backup)} categories")
    _icon_backup.clear()
