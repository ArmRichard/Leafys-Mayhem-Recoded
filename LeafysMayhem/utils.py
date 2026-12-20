from __future__ import annotations

import json
import os
import struct
import threading
from pathlib import Path

from unrealsdk import logging

_active_sock = None
_send_lock = threading.Lock()


def log(msg: str) -> None:
    logging.info(f"[AP] {msg}")


def register_active_socket(sock) -> None:
    global _active_sock
    _active_sock = sock


def clear_active_socket() -> None:
    global _active_sock
    _active_sock = None


def get_active_socket():
    return _active_sock


def send_frame(sock, payload: bytes, opcode: int = 0x1) -> None:
    b1 = 0x80 | opcode
    length = len(payload)
    mask_key = os.urandom(4)
    masked_payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    if length <= 125:
        header = struct.pack("BB", b1, 0x80 | length)
    elif length <= 0xFFFF:
        header = struct.pack("!BBH", b1, 0x80 | 126, length)
    else:
        header = struct.pack("!BBQ", b1, 0x80 | 127, length)
    with _send_lock:
        sock.sendall(header + mask_key + masked_payload)


def send_json(packet: dict) -> bool:
    sock = _active_sock
    if sock is None:
        return False
    try:
        send_frame(sock, json.dumps([packet]).encode("utf-8"))
    except Exception as e:
        log(f"<send failed> {e!r}")
        return False
    return True


_MOD_DIR = Path(__file__).parent
_LOCATIONS_FILE = _MOD_DIR / "locations.json"  # shared fallback
_location_ids: dict[str, int] = {}  # in-code name -> AP id (what gets sent)
_location_ap_names: dict[str, str] = {}  # in-code name -> AP location name (for logs)
_location_norm: dict[str, str] = {}  # normalized in-code name -> in-code name
_location_ap_ids: dict[str, int] = {}  # AP location name -> AP id (for goals)
_location_ap_norm_ids: dict[str, int] = {}  # normalized AP name -> AP id


def _normalize_name(name: str) -> str:
    """Compare names without case, spaces or punctuation."""
    return "".join(ch for ch in str(name).casefold() if ch.isalnum())


def _parse_row(row) -> tuple[str, str, object] | None:
    """One row is [ap_name, code_name, ap_id] or {"ap_name","code_name","id"}."""
    if isinstance(row, dict):
        ap_name = row.get("ap_name", row.get("APlocationname", ""))
        code_name = row.get("code_name", row.get("incodelocationname"))
        ap_id = row.get("id", row.get("ap_id", row.get("aplocationid")))
    elif isinstance(row, (list, tuple)) and len(row) == 3:
        ap_name, code_name, ap_id = row
    else:
        return None
    if not isinstance(code_name, str) or not code_name:
        return None
    return str(ap_name), code_name, ap_id


def _locations_file_for(game_name: str | None) -> Path:
    # One file per game, because the AP ids and in-code names differ:
    #   locations_wonderlands.json  /  locations_bl3.json
    # A plain locations.json is used if the game's own file doesn't exist.
    if game_name:
        specific = _MOD_DIR / (
            "locations_wonderlands.json" if "wonderlands" in game_name.lower() else "locations_bl3.json"
        )
        if specific.exists():
            return specific
    return _LOCATIONS_FILE


def load_location_ids(game_name: str | None = None) -> None:
    # The file is a list of rows, one per check, in the order
    #   AP location name, in-code location name, AP location id
    # either as arrays:  ["Kill: Mouthpiece (AP)", "Kill: Mouthpiece", 1234]
    # or as objects:     {"ap_name": "...", "code_name": "...", "id": 1234}
    # The mod looks a check up by its in-code name (what the hooks produce) and
    # sends the integer id to the server; the AP name is only used in logs.
    # The older {"code name": id} object form is still accepted.
    _location_ids.clear()
    _location_ap_names.clear()
    _location_norm.clear()
    # Keep AP names learned from the server data package: ap_reload_locations
    # can run while connected with a goal that waits for one of them.
    path = _locations_file_for(game_name)
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        log(f"<locations> {path} not found - no checks will be sent")
        return
    except Exception as e:
        log(f"<locations> couldn't read {path}: {e!r} - no checks will be sent")
        return
    log(f"<locations> reading {path.name} for {game_name or 'unknown game'}")

    if isinstance(raw, dict):
        rows = [("", name, ap_id) for name, ap_id in raw.items()]
    elif isinstance(raw, list):
        rows = []
        unfinished = 0
        for i, row in enumerate(raw):
            parsed = _parse_row(row)
            if parsed is None:
                if isinstance(row, (dict, list, tuple)):
                    unfinished += 1  # blank in-code name: not filled in yet
                else:
                    log(f"<locations> skipping row {i}: expected [ap_name, code_name, id]")
                continue
            rows.append(parsed)
        if unfinished:
            log(f"<locations> {unfinished} row(s) have no in-code name yet - skipped")
    else:
        log("<locations> the file must be a list of rows - no checks will be sent")
        return

    for ap_name, code_name, ap_id in rows:
        if ap_id in (None, ""):
            continue
        if not (isinstance(ap_id, int) and not isinstance(ap_id, bool)):
            log(f"<locations> skipping {code_name!r}: id {ap_id!r} isn't an integer")
            continue
        if code_name in _location_ids:
            log(f"<locations> duplicate in-code name {code_name!r} - keeping the last one")
        _location_ids[code_name] = ap_id
        _location_ap_names[code_name] = ap_name
        if ap_name:
            _location_ap_ids[ap_name] = ap_id
    # A name that differs only in case, spaces or punctuation (for example
    # "Kill: Katagawa Ball" and "Kill: Katagawa-Ball") still finds its row,
    # as long as the normalized name is unique.
    by_norm: dict[str, list[str]] = {}
    for code_name in _location_ids:
        by_norm.setdefault(_normalize_name(code_name), []).append(code_name)
    for norm, names in by_norm.items():
        if len(names) == 1:
            _location_norm[norm] = names[0]
    ap_by_norm: dict[str, list[str]] = {}
    for ap_name in _location_ap_ids:
        ap_by_norm.setdefault(_normalize_name(ap_name), []).append(ap_name)
    for norm, names in ap_by_norm.items():
        if len(names) == 1:
            _location_ap_norm_ids[norm] = _location_ap_ids[names[0]]
    _resolve_goals()
    _check_goal_complete()
    log(f"<locations> loaded {len(_location_ids)} location id(s)")


def _find_location_name(name: str) -> str | None:
    """The row name for a check, or None. Ignores case, spaces and punctuation."""
    if name in _location_ids:
        return name
    found = _location_norm.get(_normalize_name(name))
    if found is not None and found in _location_ids:
        return found
    return None


def has_location(name: str) -> bool:
    return _find_location_name(name) is not None


def get_location_id(name: str) -> int | None:
    """The AP location id for a check name, or None if it has no row."""
    found = _find_location_name(name)
    return _location_ids.get(found) if found is not None else None


# --- Goal completion --------------------------------------------------------
# The Archipelago server does not know which checks are goals. The client
# tells it with StatusUpdate 30 when every goal location is checked. The
# world sends the goal location names in slot_data["options"]["goal"].

_CLIENT_GOAL_STATUS = 30
_goal_names: list[str] = []
_goal_ids: set[int] = set()
_goal_unresolved: set[str] = set()
_checked_ids: set[int] = set()
_goal_sent = False


def reset_goal_tracking() -> None:
    """Forget all goal state before a new connection."""
    global _goal_names, _goal_ids, _goal_unresolved, _checked_ids, _goal_sent
    _goal_names = []
    _goal_ids = set()
    _goal_unresolved = set()
    _checked_ids = set()
    _goal_sent = False


def _resolve_goals() -> None:
    global _goal_ids, _goal_unresolved
    ids: set[int] = set()
    unresolved: set[str] = set()
    for name in _goal_names:
        ap_id = _location_ap_ids.get(name)
        if ap_id is None:
            ap_id = _location_ap_norm_ids.get(_normalize_name(name))
        if ap_id is None:
            unresolved.add(name)
        else:
            ids.add(ap_id)
    _goal_ids = ids
    _goal_unresolved = unresolved


def apply_goal_slot_data(slot_data: dict | None) -> None:
    """Read the goal location names the world sends in slot_data."""
    global _goal_names
    _goal_names = []
    options = (slot_data or {}).get("options")
    if not isinstance(options, dict):
        _resolve_goals()
        return
    goal = options.get("goal")
    if isinstance(goal, str):
        goal = [goal]
    if not isinstance(goal, (list, tuple)):
        _resolve_goals()
        return
    _goal_names = [str(name) for name in goal]
    _resolve_goals()
    if _goal_names:
        log(f"<goal> goal locations: {', '.join(_goal_names)}")
    if _goal_unresolved:
        log(f"<goal> waiting for the location id of: {', '.join(sorted(_goal_unresolved))}")


def register_location_names(mapping: dict) -> None:
    """Add AP location name -> id pairs from the server data package."""
    for name, code in mapping.items():
        if not isinstance(name, str) or not name:
            continue
        if isinstance(code, bool):
            continue
        try:
            ap_id = int(code)
        except (TypeError, ValueError):
            continue
        _location_ap_ids[name] = ap_id
        _location_ap_norm_ids[_normalize_name(name)] = ap_id
    _resolve_goals()
    _check_goal_complete()


def _checked_id_set(locations) -> set[int]:
    if not isinstance(locations, (list, tuple, set)):
        return set()
    return {
        value for value in locations
        if isinstance(value, int) and not isinstance(value, bool)
    }


def set_checked_locations(locations) -> None:
    """Take the checked locations from the Connected packet."""
    global _checked_ids
    _checked_ids = _checked_id_set(locations)
    _check_goal_complete()


def add_checked_locations(locations) -> None:
    """Add the newly checked locations from a RoomUpdate packet."""
    _checked_ids.update(_checked_id_set(locations))
    _check_goal_complete()


def _check_goal_complete() -> None:
    global _goal_sent
    if _goal_sent or not _goal_names or _goal_unresolved or not _goal_ids:
        return
    if not _goal_ids <= _checked_ids:
        return
    if send_json({"cmd": "StatusUpdate", "status": _CLIENT_GOAL_STATUS}):
        _goal_sent = True
        log(f"<goal> sent goal complete: {', '.join(_goal_names)}")
    else:
        log("<goal> goal complete is ready but not connected right now")


# HUD messages must be shown on the game thread. The old timer thread made
# DisplayRolloutNotification fail silently, so checks went to the log only.
# Checks and items arrive on the network thread: they only add labels here,
# and the actor tick calls flush_notifications() to show them.
try:
    from ui_utils import hud_message as _hud_message

    _show_hud_message = _hud_message.show_hud_message
except Exception as _ui_utils_error:
    _hud_message = None
    _show_hud_message = None
    log(f"<notify> ui_utils is not available ({_ui_utils_error!r}) - using the player controller directly")

_HUD_DURATION = 5.0
_HUD_GAP = 6.0
_CHECK_NOTIFY_MAX_LABELS = 3
_pending_checks: list[str] = []
_pending_items: list[str] = []
_pending_lock = threading.Lock()
_next_hud_time = 0.0
_notify_failure_logged = False
_hud_log_count = 0
_gameplay_ready = False
_hud_busy_until = 0.0
_hud_hold_until = 0.0
_last_wait_log = 0.0


def set_gameplay_ready() -> None:
    """Call when the player character starts ticking, not in the main menu."""
    global _gameplay_ready
    _gameplay_ready = True


def hold_hud_messages(seconds: float) -> None:
    """Wait before showing messages, for example behind a mission banner."""
    global _hud_hold_until
    import time

    _hud_hold_until = max(_hud_hold_until, time.monotonic() + seconds)


def _log_hud(path: str, title: str, text: str) -> None:
    global _hud_log_count
    if _hud_log_count >= 20:
        return
    _hud_log_count += 1
    log(f"<notify> {path} called for {title!r}: {text!r}")


def _display_hud(title: str, text: str) -> bool:
    global _show_hud_message, _notify_failure_logged, _hud_busy_until
    import time

    now = time.monotonic()
    if now < _hud_busy_until or now < _hud_hold_until:
        return False
    try:
        from mods_base import get_pc

        pc = get_pc(possibly_loading=True)
        if pc is None or not _gameplay_ready:
            return False
        # Do not drop messages in the main menu. The player pawn only exists
        # once the map and the gameplay HUD are ready.
        if getattr(pc, "Pawn", None) is None:
            return False
        try:
            if len(pc.MenuStack) > 0:
                return False
        except Exception:
            pass
        if getattr(pc, "bCinematicMode", False):
            return False

        # Wait while another rollout is displaying. Calling during one can
        # crash the game. This also covers mods that use ui_utils.
        if _hud_message is not None:
            if getattr(_hud_message, "display_timer", None) is not None:
                return False
            if getattr(_hud_message, "queued_message", None) is not None:
                return False

        # Call the HUD itself. The controller call can be queued by the
        # ui_utils hook and then dropped from its timer thread.
        hud = None
        try:
            hud = pc.GetOakHUD()
        except Exception:
            pass
        if hud is None:
            hud = getattr(pc, "OakHUD", None)
        if hud is not None:
            try:
                hud.DisplayRolloutNotification(title, text, _HUD_DURATION)
                _hud_busy_until = now + _HUD_DURATION + 0.5
                _log_hud("OakHUD", title, text)
                return True
            except Exception as e:
                if not _notify_failure_logged:
                    _notify_failure_logged = True
                    log(f"<notify> OakHUD message failed: {e!r}")

        if _show_hud_message is not None:
            _show_hud_message(title, text, _HUD_DURATION)
            _hud_busy_until = now + _HUD_DURATION + 0.5
            _log_hud("ui_utils", title, text)
            return True
        pc.DisplayRolloutNotification(title, text, _HUD_DURATION)
        _hud_busy_until = now + _HUD_DURATION + 0.5
        _log_hud("player controller", title, text)
        return True
    except Exception as e:
        if not _notify_failure_logged:
            _notify_failure_logged = True
            log(f"<notify> couldn't show a HUD message: {e!r}")
        return False


def queue_item_message(label: str) -> None:
    with _pending_lock:
        if label not in _pending_items:
            _pending_items.append(label)


def flush_notifications() -> None:
    """Show queued check and item messages. Call from the game thread."""
    global _next_hud_time, _last_wait_log
    import time

    now = time.monotonic()
    if now < _next_hud_time or now < _hud_hold_until:
        return
    with _pending_lock:
        checks = list(_pending_checks)
        items = list(_pending_items)
        _pending_checks.clear()
        _pending_items.clear()
    if not checks and not items:
        return

    parts: list[tuple[str, str]] = []
    if checks:
        title = "Check sent" if len(checks) == 1 else f"Checks sent ({len(checks)})"
        text = ", ".join(checks[:_CHECK_NOTIFY_MAX_LABELS])
        rest = len(checks) - _CHECK_NOTIFY_MAX_LABELS
        if rest > 0:
            text += f" +{rest} more"
        parts.append((title, text))
    if items:
        text = ", ".join(items[:_CHECK_NOTIFY_MAX_LABELS])
        rest = len(items) - _CHECK_NOTIFY_MAX_LABELS
        if rest > 0:
            text += f" +{rest} more"
        parts.append(("Item received", text))

    if len(parts) == 1:
        title, text = parts[0]
    else:
        title = parts[0][0]
        text = f"{parts[0][1]} | {parts[1][0]}: {parts[1][1]}"

    if _display_hud(title, text):
        _next_hud_time = now + _HUD_GAP
        return

    # The HUD may not be ready yet. Put the labels back and retry soon.
    if now - _last_wait_log >= 10.0:
        _last_wait_log = now
        log(f"<notify> waiting to show {title!r}: {text!r}")
    with _pending_lock:
        _pending_checks[0:0] = checks
        _pending_items[0:0] = items
    _next_hud_time = now + 0.5


def _show_check_message(label: str) -> None:
    with _pending_lock:
        _pending_checks.append(label)


def send_location_check(name: str) -> bool:
    # Returns True only if the check was actually sent (callers that track
    # "already sent" state, like the Lucky Dice tracker, retry otherwise).
    found = _find_location_name(name)
    ap_id = _location_ids.get(found) if found is not None else None
    if ap_id is None:
        log(f"<check> {name!r} isn't in locations.json - not sending")
        return False
    label = _location_ap_names.get(found) or name
    if send_json({"cmd": "LocationChecks", "locations": [ap_id]}):
        if found != name:
            log(f"<check> {name!r} matched {found!r} in locations.json")
        log(f"<check> sent {label!r} ({found!r}) as id {ap_id}")
        _checked_ids.add(ap_id)
        _check_goal_complete()
        _show_check_message(label)
        return True
    log(f"<check> {name!r} (id {ap_id}) ready to send but not connected right now")
    return False
