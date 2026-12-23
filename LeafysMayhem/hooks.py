from __future__ import annotations

import argparse
import json
from pathlib import Path

import unrealsdk
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from mods_base import ENGINE, command, get_pc, hook

from .area_locks import note_current_map
from .challenges import check_lucky_dice
from .locks import apply_gun_locks
from .utils import (
    flush_notifications,
    has_location,
    hold_hud_messages,
    log,
    send_location_check,
    set_gameplay_ready,
)


def _read_mission_list():
    pc = get_pc()
    playthrough_index = ENGINE.GameViewport.World.GameState.CurrentPlayThrough - 1
    return pc.PlayerMissionComponent.MissionPlaythroughs[playthrough_index].MissionList


def _mission_internal_name(mission_class_str: str) -> str:
    bare = mission_class_str.split("'", 1)[1].rstrip("'") if "'" in mission_class_str else mission_class_str
    stem = bare.rsplit("/", 1)[-1].split(".")[0]
    return stem


@command(description="Print every mission's current status right now, bypassing the tick-based tracking below")
def ap_dump_missions(args: argparse.Namespace) -> None:
    try:
        mission_list = _read_mission_list()
    except Exception as e:
        log(f"<mission dump> couldn't read MissionList: {e!r}")
        return
    for mission in mission_list:
        try:
            key = str(mission.MissionClass)
            status = int(mission.Status)
        except Exception as e:
            log(f"<mission dump> couldn't read a mission's fields: {e!r}")
            continue
        log(f"<mission dump> {key} = {status}")


_logged_kill_name_fallback = False
_logged_unique_check_fallback = False


def _dump_name_like_properties(obj: UObject) -> None:
    log(f"<kill debug> scanning {obj!r} for name-like properties ...")
    try:
        for prop in obj.Class._properties():
            pname = prop.Name
            if not any(word in pname.lower() for word in ("name", "title", "display")):
                continue
            try:
                value = obj._get_field(prop)
            except Exception as e:
                value = f"<unreadable: {e!r}>"
            log(f"<kill debug>   {pname} = {value!r}")
    except Exception as e:
        log(f"<kill debug> property scan failed: {e!r}")


def _get_display_name(pawn: UObject) -> str:
    playthrough_index = ENGINE.GameViewport.World.GameState.CurrentPlayThrough - 1
    balance_state = pawn.AIBalanceState.PlayThroughs[playthrough_index]

    if bool(balance_state.bOverrideUIDisplayName):
        ui_name_asset = balance_state.DisplayUIName
        if ui_name_asset is not None:
            return str(ui_name_asset.DisplayName)

    return str(balance_state.DisplayName)


def _is_unique_pawn(pawn: UObject) -> bool:
    global _logged_unique_check_fallback
    try:
        class_path = str(pawn.Class)
    except Exception as e:
        if not _logged_unique_check_fallback:
            _logged_unique_check_fallback = True
            log(f"<kill debug> couldn't read pawn.Class to check uniqueness: {e!r}")
        return False
    return "/_unique/" in class_path.lower()


@hook("/Script/GbxGameSystemCore.DamageComponent:ReceiveHealthDepleted", Type.PRE)
def _on_health_depleted(obj: UObject, args: WrappedStruct, ret, func: BoundFunction) -> None:
    global _logged_kill_name_fallback

    try:
        owner = obj.GetOwner()
    except Exception:
        owner = None

    if owner is None:
        log("<kill> <no owner>")
        return

    try:
        name = _get_display_name(owner)
    except Exception as e:
        log(f"<kill> {owner!r} (display name lookup failed: {e!r})")
        if not _logged_kill_name_fallback:
            _logged_kill_name_fallback = True
            _dump_name_like_properties(owner)
        return

    log(f"<kill> {name}")

    if _is_unique_pawn(owner):
        send_location_check(f"Kill: {name}")


_last_mission_status: dict[str, int] = {}


# Map-entry POI checks. When the current map changes, read the game's loaded
# ZoneMapData objects (ZoneMapPOIList, the same data as the ZoneMapData_*.json
# dumps) and treat every POI whose sublevel prefix starts with the map's name
# as triggered: log its PointOfInterestObjectName, and send it if it's in
# locations.json. The ZoneMapData may not be loaded the instant the map
# changes, so this retries each tick (capped) until it sees any POIs.
# UNTESTED in-game: find_all on the ZoneMapData class, the world-name format
# and the map-name -> sublevel-prefix match are all assumptions; the logs
# below are there to show which one is wrong if nothing happens.
_POI_MAX_ATTEMPTS = 600
_poi_world: str | None = None
_poi_attempts = 0
_poi_done = False


def _short_object_name(obj) -> str:
    return _full_object_path(obj).rsplit(".", 1)[-1]


def _full_object_path(obj) -> str:
    text = str(obj)
    if "'" in text:
        text = text.split("'", 1)[1].rstrip("'")
    return text


def _is_wonderlands() -> bool:
    from . import _detect_game_name

    return "wonderlands" in _detect_game_name().lower()


# In Wonderlands the POI id is written the way the game prints actors, with
# the full map path (e.g. "/Game/Maps/Zone_1/Tutorial/Tutorial_P.Tutorial_P:
# PersistentLevel.<Actor>"), instead of the short sublevel prefix that
# ZoneMapData stores. The path used is the CURRENT map's, so a POI that lives
# in a streamed sublevel gets the persistent map's path, which may not match
# that sublevel's real path - untested in-game.
def _poi_check_name(raw_name: str, world_path: str) -> str:
    if not _is_wonderlands() or ":" not in raw_name:
        return raw_name
    return f"{world_path}:{raw_name.split(':', 1)[1]}"


@command(description="Write every POI from the loaded ZoneMapData to pois_<map>.json next to the mod")
def ap_dump_pois(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    try:
        world_path = _full_object_path(ENGINE.GameViewport.World)
        world = world_path.rsplit(".", 1)[-1]
    except Exception as e:
        log(f"<poi dump> couldn't read the current map: {e!r}")
        return

    zones: dict[str, list[dict]] = {}
    try:
        for zone_map in unrealsdk.find_all("ZoneMapData_Base_C", False):
            pois: list[dict] = []
            for poi in zone_map.ZoneMapPOIList:
                raw_name = str(poi.PointOfInterestObjectName)
                entry: dict = {
                    "name": raw_name,
                    "check_name": _poi_check_name(raw_name, world_path),
                    "type": _short_object_name(poi.PointOfInterestType),
                }
                try:
                    t = poi.PointOfInterestTransform.Translation
                    entry["x"], entry["y"], entry["z"] = float(t.X), float(t.Y), float(t.Z)
                except Exception:
                    pass
                pois.append(entry)
            zones[_short_object_name(zone_map)] = pois
    except Exception as e:
        log(f"<poi dump> couldn't read ZoneMapData: {e!r}")
        return

    if not zones:
        log("<poi dump> no ZoneMapData objects found")
        return

    out_path = Path(__file__).parent / f"pois_{world}.json"
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"map": world, "zones": zones}, f, indent=2)
    except Exception as e:
        log(f"<poi dump> couldn't write {out_path}: {e!r}")
        return

    total = sum(len(p) for p in zones.values())
    log(f"<poi dump> wrote {total} POIs from {len(zones)} zone(s) to {out_path}")


_DICE_CLASS_PATHS = (
    "/Game/InteractiveObjects/CrewChallenges/GoldenDice/_Design/IO_Challenge_GoldenDice.IO_Challenge_GoldenDice_C",
    "/Game/InteractiveObjects/CrewChallenges/GoldenDice/_Design/IO_Challenge_GoldenDice_Tier1.IO_Challenge_GoldenDice_Tier1_C",
)


# Class names come from the strings in Abyss_P.umap (IO_Challenge_GoldenDice_C
# and IO_Challenge_GoldenDice_Tier1_C); the find_class/find_all calls and the
# location read below are untested in-game. Only dice actors that are loaded
# in the current map show up.
@command(description="Write every loaded golden dice actor (name + position) to dice_<map>.json next to the mod")
def ap_dump_dice(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    try:
        world = _short_object_name(ENGINE.GameViewport.World)
    except Exception as e:
        log(f"<dice dump> couldn't read the current map: {e!r}")
        return

    dice: list[dict] = []
    for class_path in _DICE_CLASS_PATHS:
        class_name = class_path.rsplit(".", 1)[-1]
        try:
            actors = list(unrealsdk.find_all(unrealsdk.find_class(class_path), False))
        except Exception as e:
            log(f"<dice dump> find_class/find_all failed for {class_name}: {e!r}")
            try:
                actors = list(unrealsdk.find_all(class_name, False))
            except Exception as e2:
                log(f"<dice dump> fallback find_all failed for {class_name}: {e2!r}")
                continue
        for actor in actors:
            entry: dict = {"name": _full_object_path(actor), "class": class_name}
            try:
                loc = actor.K2_GetActorLocation()
                entry["x"], entry["y"], entry["z"] = float(loc.X), float(loc.Y), float(loc.Z)
            except Exception as e:
                entry["location_error"] = repr(e)
            dice.append(entry)

    if not dice:
        log("<dice dump> no golden dice actors found in the loaded map")
        return

    out_path = Path(__file__).parent / f"dice_{world}.json"
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"map": world, "dice": dice}, f, indent=2)
    except Exception as e:
        log(f"<dice dump> couldn't write {out_path}: {e!r}")
        return
    log(f"<dice dump> wrote {len(dice)} dice to {out_path}")


def _check_map_pois() -> None:
    global _poi_world, _poi_attempts, _poi_done

    try:
        world_path = _full_object_path(ENGINE.GameViewport.World)
        world = world_path.rsplit(".", 1)[-1]
    except Exception as e:
        log(f"World path unable to be found {e!r}")
        return

    if world != _poi_world:
        _poi_world = world
        _poi_attempts = 0
        _poi_done = False
        log(f"<poi> entered map {world}")

    if _poi_done:
        return

    _poi_attempts += 1
    if _poi_attempts > _POI_MAX_ATTEMPTS:
        _poi_done = True
        log(f"<poi> gave up on {world}: no ZoneMapData POIs found after {_POI_MAX_ATTEMPTS} ticks")
        return

    token = world.split("_")[0].lower()
    total = 0
    matched: list[tuple[str, str]] = []
    prefixes: set[str] = set()
    try:
        for zone_map in unrealsdk.find_all("ZoneMapData_Base_C", False):
            for poi in zone_map.ZoneMapPOIList:
                total += 1
                name = str(poi.PointOfInterestObjectName)
                prefix = name.split(":", 1)[0]
                prefixes.add(prefix)
                if prefix.lower().startswith(token):
                    matched.append((name, _short_object_name(poi.PointOfInterestType)))
    except Exception as e:
        if _poi_attempts == 1:
            log(f"<poi> couldn't read ZoneMapData: {e!r}")
        return

    if total == 0:
        return

    _poi_done = True
    log(f"<poi> {len(matched)} of {total} POIs match map {world} (token {token!r})")
    if not matched:
        log(f"<poi> no match - sublevel prefixes seen: {sorted(prefixes)[:20]}")
    for name, poi_type in matched:
        check_name = _poi_check_name(name, world_path)
        log(f"<poi> triggered {check_name} ({poi_type})")
        if has_location(check_name):
            send_location_check(check_name)

# Private helper function for running through
_failures: dict[str, int] = {}

def _run_step(tag: str, fn, *, max_failures: int = 5) -> None:
    if _failures.get(tag, 0) >= max_failures:
        return
    try:
        fn()
        _failures[tag] = 0
    except Exception as e:
        count = _failures.get(tag, 0) + 1
        _failures[tag] = count
        log(f"<{tag}> ({count}/{max_failures}) {e!r}")


# Now using the PlayerTick instead of Entity updates to check hooks. Reduces the amount of ticks from hundreds every frame to just a few. Might
# need readjusting for enemy randomizer functionality if added later.
@hook("/Script/Engine.PlayerController:PlayerTick", Type.POST)
def _on_actor_tick(obj: UObject, args: WrappedStruct, ret, func: BoundFunction) -> None:
    # HUD messages must run on the game thread. The old timer thread made the
    # game drop them, so checks only reached the log.

    _run_step("flush_notifs", flush_notifications())

    # Gun locks are one-time pool mutations. The loot pools may not be loaded
    # when the slot data arrives, so this retries from the game thread until
    # every pool is resolved, then stops (see locks.py). Due to this necessity,
    # gun locks are withheld from the 5 check system for running steps.
    try:
        apply_gun_locks()
    except Exception as e:
        log(f"<gun> unexpected error: {e!r}")

    # The player character is ticking, so the gameplay HUD exists. Messages
    # queued in the main menu may show now.
    set_gameplay_ready()

    _run_step("check_pois", _check_map_pois())
    _run_step("note_map", note_current_map())

    # Wonderlands only. Adds new GUIDs to the collected list to become checks.
    _run_step("check_dice", check_lucky_dice())

    try:
        mission_list = _read_mission_list()
    except Exception:
        return


    for mission in mission_list:
        try:
            key = str(mission.MissionClass)
            status = int(mission.Status)
        except Exception:
            continue
        if _last_mission_status.get(key) != status:
            _last_mission_status[key] = status
            log(f"<mission status> {key} -> {status}")
            if status == 2:
                # The mission complete banner covers the HUD for about 8 s.
                hold_hud_messages(9.0)
                send_location_check(_mission_internal_name(key))
