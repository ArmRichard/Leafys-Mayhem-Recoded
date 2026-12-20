from __future__ import annotations

import argparse
import re

from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from mods_base import ENGINE, command, hook

from .utils import log

WONDERLANDS_AREAS: dict[str, str] = {
    "Tutorial": "Tutorial",
    "Intro": "Intro",
    "Hubtown": "Hubtown",
    "Graveyard": "Graveyard",
    "Climb": "Climb",
    "Goblin": "Goblin",
    "Mushroom": "Mushroom",
    "SeaBed": "Sea Bed",
    "Oasis": "Oasis",
    "Sands": "Sands",
    "Pirate": "Pirate",
    "Pyramid": "Pyramid",
    "PyramidBoss": "Pyramid Boss",
    "Abyss": "Abyss",
    "AbyssBoss": "Abyss Boss",
    "Beanstalk": "Beanstalk",
    "EndlessDungeon": "Endless Dungeon",
    "LootRoom": "Loot Room",
    "Dungeon": "Dungeon",
    "Overworld": "Overworld",
}

BL3_AREAS: dict[str, str] = {
    "Covenant Pass": "Covenant Pass",
    "The Droughts": "The Droughts",
    "Ascension Bluff": "Ascension Bluff",
    "Meridian Outskirts": "Meridian Outskirts",
    "Meridian Metroplex": "Meridian Metroplex",
    "Lectra City": "Lectra City",
    "Skywell-27": "Skywell-27",
    "Atlas HQ": "Atlas HQ",
    "Athenas": "Athenas",
    "Forgotten Basilica": "Forgotten Basilica",
    "Floodmoor Basin": "Floodmoor Basin",
    "The Anvil": "The Anvil",
    "Jakobs Estate": "Jakobs Estate",
    "Voracious Canopy": "Voracious Canopy",
    "Ambermire": "Ambermire",
    "Blackbarrel Cellars": "Blackbarrel Cellars",
    "Floating Tomb": "Floating Tomb",
    "Devil's Razor": "Devil's Razor",
    "Splinterlands": "Splinterlands",
    "Carnivora": "Carnivora",
    "Guts of Carnivora": "Guts of Carnivora",
    "Cathedral of the Twin Gods": "Cathedral of the Twin Gods",
    "The Great Vault": "The Great Vault",
    "Desolation's Edge": "Desolation's Edge",
    "Tazendeer Ruins": "Tazendeer Ruins",
    "Pyre of Stars": "Pyre of Stars",
    "Destroyer's Rift": "Destroyer's Rift",
    "Midnight Cairn": "Midnight Cairn",
    "Minos Prime": "Minos Prime",
    "The Heck Hole": "The Heck Hole",
    "Villa Ultraviolet": "Villa Ultraviolet",
    "Spendopticon": "Spendopticon",
    "Impound Deluxe": "Impound Deluxe",
    "Compactor": "Compactor",
    "Jack's Secret": "Jack's Secret",
    "VIP Tower": "VIP Tower",
    "Skittermaw Basin": "Skittermaw Basin",
    "Cursehaven": "Cursehaven",
    "Dustbound Archives": "Dustbound Archives",
    "Cankerwood": "Cankerwood",
    "Negul Neshai": "Negul Neshai",
    "Heart's Desire": "Heart's Desire",
    "Blastplains": "Blastplains",
    "Ashfall Peaks": "Ashfall Peaks",
    "Obsidian Forest": "Obsidian Forest",
    "Bloodsun Canyon": "Bloodsun Canyon",
    "Crater's Edge": "Crater's Edge",
    "Castle Crimson": "Castle Crimson",
    "Sapphire Run": "Sapphire Run",
    "Benediction of Pain": "Benediction of Pain",
    "Vaulthalla": "Vaulthalla",
    "Eschaton Row": "Eschaton Row",
    "Enoch's Grove": "Enoch's Grove",
    "Karass Canyon": "Karass Canyon",
    "Scryer's Crypt": "Scryer's Crypt",
    "Stormblind Complex": "Stormblind Complex",
    "Darkthirst Dominion": "Darkthirst Dominion",
}

START_AREAS: dict[str, set[str]] = {
    "wl": {"Tutorial", "Intro"},
    "bl3": {"Covenant Pass", "The Heck Hole", "Villa Ultraviolet"},
}

ALIASES: dict[str, str] = {
    "thedroughts": "The Droughts",
    "droughts": "The Droughts",
    "prologue": "The Droughts",
    "covenantpass": "Covenant Pass",
    "recruitment": "Covenant Pass",
    "seabed": "SeaBed",
    "hubtown": "Hubtown",
    "endlessdungeon": "Endless Dungeon",
    "lootroom": "Loot Room",
}

BL3_ALIASES: dict[str, str] = {
    "sacrifice": "Ascension Bluff",
    "desert": "Devil's Razor",
    "motorcade": "Splinterlands",
    "motorcadefestival": "Carnivora",
    "motorcadeinterior": "Guts of Carnivora",
    "desertvault": "Cathedral of the Twin Gods",
    "desertboss": "The Great Vault",
    "finalboss": "Destroyer's Rift",
    "outskirts": "Meridian Outskirts",
    "city": "Meridian Metroplex",
    "towers": "Lectra City",
    "orbitalplatform": "Skywell-27",
    "atlashq": "Atlas HQ",
    "cityboss": "Forgotten Basilica",
    "monastery": "Athenas",
    "wetlands": "Floodmoor Basin",
    "prison": "The Anvil",
    "mansion": "Jakobs Estate",
    "marshfields": "Ambermire",
    "watership": "Voracious Canopy",
    "wetlandsvault": "Blackbarrel Cellars",
    "wetlandsboss": "Floating Tomb",
    "desolate": "Desolation's Edge",
    "beach": "Tazendeer Ruins",
    "crypt": "Pyre of Stars",
    "raid": "Midnight Cairn",
    "guardiantakedown": "Minos Prime",
    "bloodyharvest": "The Heck Hole",
    "cartels": "Villa Ultraviolet",
    "strip": "Spendopticon",
    "impound": "Impound Deluxe",
    "trashtown": "Compactor",
    "core": "Jack's Secret",
    "towerlair": "VIP Tower",
    "lake": "Skittermaw Basin",
    "village": "Cursehaven",
    "archive": "Dustbound Archives",
    "woods": "Cankerwood",
    "camp": "Negul Neshai",
    "venue": "Heart's Desire",
    "frontier": "Blastplains",
    "lodge": "Ashfall Peaks",
    "forest": "Obsidian Forest",
    "facility": "Bloodsun Canyon",
    "craterboss": "Crater's Edge",
    "anger": "Castle Crimson",
    "chase": "Sapphire Run",
    "experiment": "Benediction of Pain",
    "eldorado": "Vaulthalla",
    "noir": "Eschaton Row",
    "cabin": "Enoch's Grove",
    "pandoramystery": "Karass Canyon",
    "nekromystery": "Scryer's Crypt",
    "frostsite": "Stormblind Complex",
    "sacrificeboss": "Darkthirst Dominion",
}

OVERWORLD = "Overworld"

_locked: set[str] | None = None
_game_key: str | None = None
_enabled = False
_area_item_ids: dict[int, str] = {}
_area_groups: dict[str, str] = {}
_unknown_maps: set[str] = set()
_seen_logs: set[str] = set()
_blocked_logs: set[tuple[str, str]] = set()
_last_world: str | None = None
_LOOKUP: dict[str, dict[str, str]] = {}


def _is_wonderlands() -> bool:
    try:
        from . import _detect_game_name

        return "wonderlands" in _detect_game_name().lower()
    except Exception:
        return True


def _game_key_name() -> str:
    return "wl" if _is_wonderlands() else "bl3"


def game_areas() -> dict[str, str]:
    return WONDERLANDS_AREAS if _is_wonderlands() else BL3_AREAS


def area_locks_enabled() -> bool:
    return _enabled


def area_item_count() -> int:
    """How many area keys this slot sent in slot_data."""
    return len(_area_item_ids)


def area_status() -> tuple[list[str], list[str]]:
    """(open, locked) map names in game menu order, for the AP tab."""
    areas = game_areas()
    if not _enabled:
        return [areas[key] for key in areas], []
    locked = _ensure()
    open_areas = [areas[key] for key in areas if key not in locked]
    locked_areas = [areas[key] for key in areas if key in locked]
    return open_areas, locked_areas


def _ensure() -> set[str]:
    """Return the locked set, building it for the current game on first use."""
    global _locked, _game_key
    key = _game_key_name()
    if _locked is None or _game_key != key:
        _game_key = key
        areas = game_areas()
        _locked = set(areas) - START_AREAS[key] - {OVERWORLD}
        log(f"<area> {len(_locked)} area locks ready for {'Wonderlands' if key == 'wl' else 'Borderlands 3'}")
    return _locked


def _normalize(text: object) -> str:
    s = str(text)
    if s.lower() in ("none", "null", "''"):
        return ""
    # Object strings look like Class'/Game/Maps/Name.Name'. Only strip that shape:
    # map names such as Devil's Razor contain an apostrophe of their own.
    quoted = re.match(r"^[A-Za-z_][A-Za-z0-9_]*'(.+)'$", s)
    if quoted:
        s = quoted.group(1)
    s = s.split(":", 1)[0].rsplit("/", 1)[-1].split(".", 1)[0]
    s = re.sub(r"^(DAF_)?ZoneMapData_", "", s, flags=re.IGNORECASE)
    while True:
        shorter = re.sub(r"_(p|dynamic|persistent|level|zone)$", "", s, flags=re.IGNORECASE)
        if shorter == s:
            break
        s = shorter
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _lookup() -> dict[str, str]:
    game_key = _game_key_name()
    cached = _LOOKUP.get(game_key)
    if cached is not None:
        return cached
    table: dict[str, str] = {}
    areas = game_areas()
    for key, display in areas.items():
        table[_normalize(key)] = key
        table[_normalize(display)] = key
    for alias, key in {**ALIASES, **BL3_ALIASES}.items():
        if key in areas:
            table.setdefault(_normalize(alias), key)
    table[_normalize(OVERWORLD)] = OVERWORLD
    _LOOKUP[game_key] = table
    return table


def area_from_name(name: object) -> str | None:
    """Turn a map name, URL or display name into a canonical area name."""
    normalized = _normalize(name)
    if not normalized:
        return None
    if "overworld" in normalized:
        return OVERWORLD
    return _lookup().get(normalized)


def current_area() -> str | None:
    try:
        return area_from_name(ENGINE.GameViewport.World)
    except Exception:
        return None


def unlock_area(name: str, reason: str = "") -> bool:
    area = area_from_name(name)
    if area is None:
        log(f"<area> unknown area {name!r} - use one of {', '.join(game_areas().values())}")
        return False
    if area == OVERWORLD:
        log("<area> the Overworld is never locked")
        return True
    _ensure().discard(area)
    _reset_log_state()
    suffix = f" ({reason})" if reason else ""
    log(f"<area> unlocked {game_areas()[area]}{suffix}")
    return True


def lock_area(name: str) -> bool:
    area = area_from_name(name)
    if area is None:
        log(f"<area> unknown area {name!r} - use one of {', '.join(game_areas().values())}")
        return False
    if area == OVERWORLD:
        log("<area> the Overworld cannot be locked")
        return False
    _ensure().add(area)
    _reset_log_state()
    log(f"<area> locked {game_areas()[area]}")
    return True


def note_current_map() -> None:
    """Log the area the player enters; called from the player tick."""
    global _last_world
    try:
        world = str(ENGINE.GameViewport.World)
    except Exception:
        return
    if world == _last_world:
        return
    _last_world = world
    area = area_from_name(world)
    if area is None:
        return
    log(f"<area> entered {game_areas().get(area, area)}")


def _as_map_name(value: object) -> str | None:
    try:
        text = str(value)
    except Exception:
        return None
    return text if _normalize(text) else None


def _station_map_name(data: object, prefer_travel: bool = False) -> str | None:
    """Map name of a station.

    A level portal object describes the station you are standing at, so its
    TravelToMapName is the destination. A destination station data object
    describes the station you are going to, so its StationMapName is the
    destination. Try the relevant field first, then the other one. A field
    that names no known area (a soft object path, say) is skipped when a
    later field names an area; if none does, the first name is returned.
    """
    if data is None:
        return None
    names: list[str] = []

    def add(value: object) -> None:
        name = _as_map_name(value)
        if name is not None:
            names.append(name)

    fields = ("TravelToMapName",) if prefer_travel else ("StationMapName", "TravelToMapName")
    for field in fields:
        try:
            add(getattr(data, field))
        except Exception:
            pass
    if prefer_travel:
        try:
            add(_station_map_name(data.DestinationStation))
        except Exception:
            pass
        try:
            add(getattr(data, "StationMapName"))
        except Exception:
            pass
    try:
        add(data.GetStationMapName())
    except Exception:
        pass
    for name in names:
        if area_from_name(name) is not None:
            return name
    return names[0] if names else None


def _log_once(key: str, message: str, limit: int = 300) -> None:
    """Log a diagnostic line one time, so hooks do not flood the log."""
    if key in _seen_logs or len(_seen_logs) >= limit:
        return
    _seen_logs.add(key)
    log(message)


def _log_hook(name: str) -> None:
    _log_once(f"hook:{name}", f"<area> hook {name} fired")


def _reset_log_state(reset_seen: bool = False) -> None:
    """Clear the block log dedup; reset_seen also forgets one-time lines."""
    _blocked_logs.clear()
    if reset_seen:
        _unknown_maps.clear()
        _seen_logs.clear()


def _block_area(area: str | None, name: str, source: str):
    """Return Block when the area is locked and the player is not in it."""
    if not _enabled or area is None or area == OVERWORLD:
        return None
    here = current_area()
    if area == here:
        return None
    if area not in _ensure():
        return None
    key = (source, area)
    if key not in _blocked_logs:
        _blocked_logs.add(key)
        log(f"<area> blocked {source} to {game_areas()[area]} (map {name})")
    return Block


def _block_if_locked(destination: object, source: str, prefer_travel: bool = False):
    if not _enabled or destination is None:
        return None
    name = _station_map_name(destination, prefer_travel)
    if name is None:
        try:
            detail = repr(destination)[:160]
        except Exception:
            detail = "?"
        _log_once(f"noname:{source}", f"<area> {source}: could not read a map name from {detail}")
        return None
    area = area_from_name(name)
    if area is None:
        if name not in _unknown_maps:
            _unknown_maps.add(name)
            log(f"<area> not locking unknown map {name!r}")
        return None
    return _block_area(area, name, source)


def _cancel_travel_countdown(source: str) -> None:
    """Ask the player controller to cancel a blocked travel countdown."""
    try:
        pc = _live_pc()
        if pc is None:
            return
        # ETravelStatus.Cancelled_OpenMenu = 2, the game's own cancel reason.
        pc.ServerInterruptTravelToStation(CancelStatus=2)
    except Exception as e:
        _log_once(
            f"cancel:{type(e).__name__}",
            f"<area> {source}: could not cancel the travel countdown ({e!r})",
        )


def _url_areas(url: object) -> tuple[list[str], str]:
    """Areas named by a travel URL, and a map name to show in the log."""
    try:
        text = str(url).strip().strip('"')
    except Exception:
        return [], ""
    if not text:
        return [], ""
    for prefix in ("open ", "travel "):
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
            break
    text = text.split("#", 1)[0]
    base, _, query = text.partition("?")
    base = base.strip().strip('"')
    map_name = _as_map_name(base) or ""
    base_area = area_from_name(base) if base else None
    if base_area is not None:
        return [base_area], map_name or base
    # The base is not a known area (for example the Loader map). A travel URL
    # can carry the real map in its options, so try the option values too.
    areas: list[str] = []
    option_map = ""
    for token in re.split(r"[?&=/]", query):
        token = token.strip().strip('"')
        if not token:
            continue
        area = area_from_name(token)
        if area is not None and area not in areas:
            areas.append(area)
            if not option_map:
                option_map = token
    return areas, option_map or map_name


def _check_travel_url(args: WrappedStruct, hook_name: str):
    if not _enabled:
        return None
    _log_hook(hook_name)
    url = None
    for field in ("URL", "Url", "TravelURL"):
        try:
            value = getattr(args, field)
        except Exception:
            continue
        if value is not None:
            url = value
            break
    if url is None:
        _log_once(f"nourl:{hook_name}", f"<area> {hook_name}: no URL argument to check")
        return None
    areas, map_name = _url_areas(url)
    if not areas:
        try:
            text = str(url)[:200]
        except Exception:
            text = "?"
        _log_once(f"url:{text}", f"<area> travel URL not locked: {text!r}")
        return None
    for area in areas:
        result = _block_area(area, map_name, "travel")
        if result is not None:
            return result
    return None


def _station_arg(args: WrappedStruct, *fields: str) -> object | None:
    for field in fields:
        try:
            value = getattr(args, field)
        except Exception:
            continue
        if value is not None:
            return value
    return None


def _list_cell_index(args: WrappedStruct) -> int | None:
    try:
        cell = args.ListItem
        if cell is None:
            return None
        return int(cell.ListIndex)
    except Exception:
        return None


def _menu_level(obj: UObject, index: int) -> tuple[str | None, str]:
    """Area and raw map name of the zone map at a LevelListData cell index."""
    if index < 0:
        return None, ""
    try:
        zone_map = obj.LevelListData[index]
    except Exception as e:
        _log_once(
            f"level:{type(e).__name__}",
            f"<area> OnLevelClicked: could not read LevelListData ({e!r})",
        )
        return None, ""
    if zone_map is None:
        return None, ""
    try:
        name = str(zone_map)
    except Exception:
        return None, ""
    return area_from_name(name), name


def apply_slot_data(slot_data: dict | None) -> None:
    """Read the area item ids the world sends in slot_data."""
    global _enabled, _locked, _game_key
    data = slot_data or {}
    _reset_log_state(reset_seen=True)
    _area_item_ids.clear()
    _area_groups.clear()
    for area_name, group in (data.get("area_groups") or {}).items():
        area = area_from_name(area_name)
        if area is not None:
            _area_groups[area] = str(group)
    _enabled = bool(data.get("area_locks", False))
    if not _enabled:
        if _locked is not None:
            _locked.clear()
        log("<area> locks are off for this slot")
        return
    unlocks = data.get("area_unlocks") or {}
    added = 0
    for item_id, value in unlocks.items():
        try:
            key = int(item_id)
        except (TypeError, ValueError):
            continue
        area = area_from_name(value)
        if area is None:
            log(f"<area> slot data has unknown area {value!r}")
            continue
        _area_item_ids[key] = area
        added += 1
    log(f"<area> {added} area item(s) from slot data")
    # Lock exactly the maps this seed has an item for. A map without checks has
    # no item, and locking it would block the story with no way to open it.
    # Pin the game key, or the next _ensure() rebuilds the full static list.
    _game_key = _game_key_name()
    _locked = set(_area_item_ids.values()) - START_AREAS[_game_key] - {OVERWORLD}
    log(f"<area> {len(_locked)} map(s) locked for this slot")


def handle_item_received(item_id: object) -> str | None:
    """Unlocks an area for an item. Returns a HUD label if it changed."""
    if not _enabled:
        return None
    try:
        key = int(item_id)
    except (TypeError, ValueError):
        return None
    area = _area_item_ids.get(key)
    if area is None or area not in _ensure():
        return None
    unlock_area(area, f"item {key}")
    return f"{game_areas().get(area, area)} Access"


def reset_for_connection() -> None:
    """Start a new connect with the default locks for the selected game."""
    global _locked, _game_key, _enabled, _last_world
    _locked = None
    _game_key = None
    _enabled = False
    _area_item_ids.clear()
    _area_groups.clear()
    _reset_log_state(reset_seen=True)
    _last_world = None


@hook("/Script/GbxTravelStation.TravelStationComponentBase:TravelToStation", Type.PRE)
def _on_travel_to_station(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
) -> type[Block] | None:
    try:
        destination = args.DestinationStationData
    except Exception:
        return None
    return _block_if_locked(destination, "level travel")


@hook("/Script/GbxTravelStation.FastTravelStationComponent:FastTravelToStation", Type.PRE)
def _on_fast_travel_to_station(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
) -> type[Block] | None:
    try:
        destination = args.DestinationStationData
    except Exception:
        return None
    return _block_if_locked(destination, "fast travel")


def _level_portal_destination(obj: object) -> tuple[object | None, str]:
    """The level travel data that ActivateLevelTravel will use, and its source.

    A level portal can hold its destinations in LevelTravelDataList and pick
    one by condition. GetLevelTravelStationData() returns the picked data.
    Without that, use LevelTravelData, then a list entry only if the list
    has one entry or TravelDataSelection picks it. Never guess between many.
    """
    try:
        data = obj.GetLevelTravelStationData()
    except Exception:
        data = None
    if data is not None:
        return data, "GetLevelTravelStationData"
    try:
        data = obj.LevelTravelData
    except Exception:
        data = None
    if data is not None:
        return data, "LevelTravelData"
    try:
        entries = list(obj.LevelTravelDataList or ())
    except Exception:
        entries = []
    picked: list[tuple[object, object]] = []
    for entry in entries:
        try:
            item = entry.LevelTravelData
        except Exception:
            continue
        if item is not None:
            picked.append((entry, item))
    if len(picked) == 1:
        return picked[0][1], "LevelTravelDataList"
    if len(picked) > 1:
        try:
            selection = str(obj.TravelDataSelection or "").strip()
        except Exception:
            selection = ""
        if selection and selection.lower() != "none":
            for entry, item in picked:
                try:
                    if str(entry.TravelDataSelection or "").strip() == selection:
                        return item, "LevelTravelDataList"
                except Exception:
                    continue
    return None, f"no active data ({len(picked)} list candidate(s))"


@hook("/Script/GbxTravelStation.LevelTravelStationComponent:ActivateLevelTravel", Type.PRE)
def _on_activate_level_travel(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
) -> type[Block] | None:
    if not _enabled:
        return None
    destination, via = _level_portal_destination(obj)
    if destination is None:
        _log_once(f"portal:none:{via}", f"<area> level portal: no travel data ({via})")
        return None
    name = _station_map_name(destination, prefer_travel=True)
    _log_once(f"portal:map:{name}", f"<area> level portal: {via} gives map {name!r}")
    return _block_if_locked(destination, "level portal", prefer_travel=True)


@hook("/Script/Engine.PlayerController:ClientTravel", Type.PRE)
def _on_client_travel(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    return _check_travel_url(args, "ClientTravel")


@hook("/Script/Engine.PlayerController:ClientTravelInternal", Type.PRE)
def _on_client_travel_internal(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    return _check_travel_url(args, "ClientTravelInternal")


@hook("/Script/Engine.PlayerController:LocalTravel", Type.PRE)
def _on_local_travel(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    return _check_travel_url(args, "LocalTravel")


@hook("/Script/OakGame.OakGameMode:CanTravelToStation", Type.PRE)
def _on_can_travel_to_station(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    if not _enabled:
        return None
    _log_hook("CanTravelToStation")
    station = _station_arg(args, "TravelStation", "DestinationStationData", "StationData")
    if station is None:
        _log_once("noarg:CanTravelToStation", "<area> CanTravelToStation: no station argument")
        return None
    if _block_if_locked(station, "fast travel") is not None:
        return (Block, False)
    return None


@hook("/Script/OakGame.OakGameMode:PrepareToTravelToStation", Type.PRE)
def _on_prepare_travel_to_station(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    if not _enabled:
        return None
    _log_hook("PrepareToTravelToStation")
    station = _station_arg(args, "TravelStation", "DestinationStationData", "StationData")
    if station is None:
        _log_once("noarg:PrepareToTravelToStation", "<area> PrepareToTravelToStation: no station argument")
        return None
    return _block_if_locked(station, "fast travel")


def _countdown_destination(obj: object) -> object | None:
    """Destination station in a travel tracker's active countdown, if any."""
    try:
        countdown = obj.TravelToStationCountdown
    except Exception:
        return None
    if countdown is None:
        return None
    try:
        return countdown.TravelStationDestination
    except Exception:
        return None


def _block_countdown(obj: object, source: str):
    """Block a tracker's travel countdown when its destination is locked."""
    destination = _countdown_destination(obj)
    if destination is None:
        return None
    _log_hook(source)
    result = _block_if_locked(destination, "fast travel")
    if result is not None:
        _cancel_travel_countdown(source)
    return result


def _tracker_from_game_mode(game_mode: object) -> object | None:
    """The travel station tracker that belongs to a game mode."""
    try:
        tracker = game_mode.GetTravelStationTracker()
        if tracker is not None:
            return tracker
    except Exception:
        pass
    try:
        return game_mode.TravelStationTracker
    except Exception:
        return None


@hook("/Script/GbxTravelStation.TravelStationTracker:TravelToStationTimer", Type.PRE)
def _on_travel_to_station_timer(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    if not _enabled:
        return None
    return _block_countdown(obj, "TravelToStationTimer")


@hook("/Script/GbxTravelStation.TravelStationTracker:OnRep_TravelToStationCountdown", Type.PRE)
def _on_travel_countdown_rep(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    """Co-op client: the host started a travel countdown and it copied to us."""
    if not _enabled:
        return None
    return _block_countdown(obj, "OnRep_TravelToStationCountdown")


@hook("/Script/OakGame.OakGameMode:CanTravelThroughStations", Type.PRE)
def _on_can_travel_through_stations(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    """Co-op gate: the server asks if travel through stations may start."""
    if not _enabled:
        return None
    tracker = _tracker_from_game_mode(obj)
    if tracker is None:
        _log_once(
            "notracker:CanTravelThroughStations",
            "<area> CanTravelThroughStations: no travel station tracker",
        )
        return None
    _log_hook("CanTravelThroughStations")
    destination = _countdown_destination(tracker)
    if destination is None:
        _log_once(
            "nodest:CanTravelThroughStations",
            "<area> CanTravelThroughStations: no destination in the travel countdown",
        )
        return None
    if _block_if_locked(destination, "fast travel") is not None:
        return (Block, False)
    return None


@hook("/Script/OakGame.GFxMapMenu:OnLevelClicked", Type.PRE)
def _on_map_menu_level_clicked(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    if not _enabled:
        return None
    _log_hook("OnLevelClicked")
    index = _list_cell_index(args)
    if index is None:
        return None
    area, name = _menu_level(obj, index)
    if area is None:
        if name:
            _log_once(f"level:{name[:80]}", f"<area> OnLevelClicked: unknown level {name[:120]!r}")
        return None
    return _block_area(area, name, "map menu travel")


@hook("/Script/OakGame.GFxMapMenu:OnFastTravelStationClicked", Type.PRE)
def _on_map_menu_station_clicked(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    if not _enabled:
        return None
    _log_hook("OnFastTravelStationClicked")
    candidates: list[str] = []
    index = _list_cell_index(args)
    if index is not None and index >= 0:
        try:
            entry = obj.FastTravelStationListData[index]
            text = str(entry.PointOfInterestObjectName)
            if _normalize(text):
                candidates.append(text)
        except Exception as e:
            _log_once(
                f"stationcell:{type(e).__name__}",
                f"<area> OnFastTravelStationClicked: could not read the station list ({e!r})",
            )
    try:
        level = obj.PlayerLevel
    except Exception:
        level = None
    if level is not None:
        try:
            candidates.append(str(level))
        except Exception:
            pass
    known = False
    for text in candidates:
        area = area_from_name(text)
        if area is None:
            continue
        known = True
        result = _block_area(area, text, "fast travel")
        if result is not None:
            return result
    if not known and candidates:
        key = "click:" + "|".join(candidates)[:120]
        _log_once(key, f"<area> fast travel click not locked, unknown map: {candidates[0][:100]!r}")
    return None


@hook("/Script/OakGame.OakPlayerController:ServerOnPlanetSelected", Type.PRE)
def _on_server_on_planet_selected(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
):
    """Log only: show which planet the galaxy map sends without a zone name."""
    if not _enabled:
        return None
    try:
        planet = args.PlanetData
    except Exception as e:
        _log_once(
            f"planetarg:{type(e).__name__}",
            f"<area> ServerOnPlanetSelected: could not read PlanetData ({e!r})",
        )
        return None
    if planet is None:
        return None
    _log_hook("ServerOnPlanetSelected")
    try:
        text = str(planet)
    except Exception:
        return None
    _log_once(f"planet:{text[:100]}", f"<area> galaxy map planet selected: {text[:120]}")
    return None


@command(description="List the area locks and the area you are in")
def ap_areas(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    here = current_area()
    state = "off" if not _enabled else "on"
    locked = _ensure()
    log(f"<area> locks are {state}; {len(_area_item_ids)} area item id(s) known")
    last_group = None
    for key, display in game_areas().items():
        group = _area_groups.get(key, "")
        if group and group != last_group:
            log(f"<area> -- {group} --")
        last_group = group
        mark = " <- you are here" if key == here else ""
        if key == OVERWORLD:
            status = "always open"
        elif not _enabled:
            status = "off"
        elif key in locked:
            status = "LOCKED"
        else:
            status = "open"
        log(f"<area>   {display}: {status}{mark}")


@command(description="Turn area locks on (for testing or a world without slot data)")
def ap_area_locks_on(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    global _enabled
    _enabled = True
    _ensure()
    _reset_log_state()
    log("<area> locks on")


@command(description="Turn area locks off")
def ap_area_locks_off(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    global _enabled
    _enabled = False
    _reset_log_state()
    log("<area> locks off")


@command(description="Unlock an area by name (for testing)")
def ap_unlock_area(args: argparse.Namespace) -> None:
    unlock_area(args.area, "command")


ap_unlock_area.add_argument("area", help="area name, for example Hubtown or the_droughts")


@command(description="Lock an area by name (for testing; the Overworld cannot be locked)")
def ap_lock_area(args: argparse.Namespace) -> None:
    global _enabled
    _enabled = True
    lock_area(args.area)


ap_lock_area.add_argument("area", help="area name, for example Hubtown or the_droughts")


@command(description="Unlock every area (for testing)")
def ap_unlock_all_areas(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    _ensure().clear()
    _reset_log_state()
    log("<area> every area is now open")


def _live_pc():
    try:
        from mods_base import get_pc

        try:
            return get_pc(possibly_loading=True)
        except TypeError:
            return get_pc()
    except Exception:
        return None


def _hook_state(hook_obj: object) -> str:
    """Text for the log: is every hook path of this hook enabled?"""
    try:
        active = int(hook_obj.get_active_count())
        total = len(hook_obj.hook_funcs)
    except Exception:
        return "unknown"
    if total <= 0:
        return "unknown"
    if active >= total:
        return "enabled"
    if active > 0:
        return f"partly enabled ({active}/{total})"
    return "NOT enabled"


def _game_mode_and_tracker() -> tuple[object | None, object | None]:
    """The game mode and the travel station tracker of the current world."""
    world = None
    try:
        world = ENGINE.GameViewport.World
    except Exception:
        pass
    game_mode = None
    tracker = None
    if world is not None:
        try:
            game_mode = world.AuthorityGameMode
        except Exception:
            game_mode = None
        try:
            game_state = world.GameState
        except Exception:
            game_state = None
        if game_state is not None:
            if game_mode is None:
                try:
                    game_mode = game_state.AuthorityGameMode
                except Exception:
                    pass
            try:
                tracker = game_state.TravelStationTracker
            except Exception:
                pass
    if tracker is None and game_mode is not None:
        tracker = _tracker_from_game_mode(game_mode)
    return game_mode, tracker


def _locked_station(tracker: object, here: str | None) -> tuple[object | None, str | None, str | None]:
    """A loaded fast travel station that leads to a locked area."""
    locked = _ensure()

    def pick(candidates: list[object]):
        for data in candidates:
            try:
                if "Default__" in str(data):
                    continue
            except Exception:
                continue
            name = _station_map_name(data)
            if name is None:
                continue
            area = area_from_name(name)
            if area is None or area == OVERWORLD or area == here or area not in locked:
                continue
            return data, area, name
        return None, None, None

    candidates: list[object] = []
    for attr in ("AllFastTravelStations", "HostFastTravelStations"):
        try:
            values = getattr(tracker, attr)
            candidates.extend(item for item in values if item is not None)
        except Exception:
            continue
    try:
        values = tracker.GetAllFastTravelStations()
        candidates.extend(item for item in values if item is not None)
    except Exception:
        pass
    data, area, name = pick(candidates)
    if data is not None:
        return data, area, name
    try:
        import unrealsdk

        loaded = [item for item in unrealsdk.find_all("FastTravelStationData", False) if item is not None]
    except Exception:
        loaded = []
    return pick(loaded)


@command(description="Fake a co-op travel request and test the multiplayer block (no second player needed)")
def ap_coop_test(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    if _is_wonderlands():
        log("<coop test> the co-op travel test is for Borderlands 3 only")
        return
    if not _enabled:
        log("<coop test> area locks are off - connect or run ap_area_locks_on first")
        return
    states = {
        "CanTravelThroughStations": _hook_state(_on_can_travel_through_stations),
        "OnRep_TravelToStationCountdown": _hook_state(_on_travel_countdown_rep),
        "LocalTravel": _hook_state(_on_local_travel),
    }
    for label, state in states.items():
        log(f"<coop test> hook {label}: {state}")
    gate_state = states["CanTravelThroughStations"]
    if gate_state == "NOT enabled" or gate_state.startswith("partly"):
        log("<coop test> the CanTravelThroughStations hook is not enabled - test not run")
        return
    pc = _live_pc()
    if pc is None:
        log("<coop test> no player controller - start a game and try again")
        return
    game_mode, tracker = _game_mode_and_tracker()
    if game_mode is None or tracker is None:
        log("<coop test> no game mode and travel tracker here - run this in solo or as the host")
        return
    station, area, name = _locked_station(tracker, current_area())
    if station is None:
        log("<coop test> no loaded fast travel station leads to a locked area - open the map or try from a hub")
        return
    display = game_areas().get(area, area)

    def gate() -> bool | None:
        try:
            return bool(game_mode.CanTravelThroughStations(pc))
        except Exception as e:
            log(f"<coop test> CanTravelThroughStations failed: {e!r}")
            return None

    # First call: the gate as it is now, without a travel request.
    normal = gate()
    # Fake the co-op client: put a locked station in the travel countdown, so
    # the hook sees the same data it sees when a client asks to travel. Then
    # call the gate the game uses to allow or refuse that request.
    countdown = None
    old = None
    blocked = None
    error = None
    try:
        countdown = tracker.TravelToStationCountdown
        old = countdown.TravelStationDestination
        countdown.TravelStationDestination = station
        written = _countdown_destination(tracker)
        if written is None or not (written == station or str(written) == str(station)):
            raise RuntimeError("the game did not keep the fake countdown destination")
        log(f"<coop test> fake co-op travel request to locked {display} (map {name})")
        blocked = gate()
    except Exception as e:
        error = e
    finally:
        if countdown is not None:
            try:
                countdown.TravelStationDestination = old
            except Exception as e:
                log(f"<coop test> could not restore the countdown destination: {e!r}")
    if error is not None:
        log(f"<coop test> could not run the fake travel request: {error}")
        return
    if blocked is None:
        log("<coop test> the gate call did not return a result - test not finished")
        return
    log(f"<coop test> gate returns {normal} without a travel request, {blocked} with locked {display} in the countdown")
    if normal is True and blocked is False:
        log(f"<coop test> PASS: the co-op gate blocked travel to locked {display}")
    elif blocked is False:
        log(
            f"<coop test> INCONCLUSIVE: the gate also returns {normal} without a travel request - "
            f"check the 'blocked fast travel to {display}' log line"
        )
    else:
        log(f"<coop test> FAIL: the co-op gate did not block travel to locked {display}")

