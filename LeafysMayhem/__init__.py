from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import threading
import uuid
import zlib
from dataclasses import dataclass
from urllib.parse import urlparse

try:
    import ssl
except ImportError:
    ssl = None

from mods_base import DropdownOption, build_mod, command

from . import area_locks as _area_locks_module
from .area_locks import (
    ap_area_locks_off,
    ap_area_locks_on,
    ap_areas,
    ap_coop_test,
    ap_lock_area,
    ap_unlock_all_areas,
    ap_unlock_area,
    apply_slot_data,
    handle_item_received,
    reset_for_connection,
)
from .chests import ap_chest_component, ap_chest_probe
from .vending import _on_vending_bought, ap_vend_probe, ap_vend_shop
from .challenges import ap_challenge_cache, ap_challenge_diff, ap_challenge_snapshot, ap_dice_check, ap_dice_state
from .hooks import _on_actor_tick, _on_health_depleted, ap_dump_dice, ap_dump_missions, ap_dump_pois
from .locks import (
    _on_get_value_of_attribute,
    ap_lock_rarity,
    ap_lock_type,
    ap_rarities,
    ap_types,
    ap_unlock_rarity,
    ap_unlock_type,
    apply_gun_slot_data,
    handle_gun_item_received,
    reset_gun_locks,
    set_item_names,
)
from .utils import (
    add_checked_locations,
    apply_goal_slot_data,
    clear_active_socket,
    get_active_socket,
    load_location_ids,
    log as _log,
    queue_item_message,
    register_active_socket,
    register_location_names,
    reset_goal_tracking,
    send_frame,
    send_json,
    set_checked_locations,
)


_GAME_CHOICES = ["Auto", "Borderlands 3", "Tiny Tina's Wonderlands"]

game_setting = DropdownOption(
    "Game",
    "Auto",
    _GAME_CHOICES,
    description="Which game this is. Auto detects it; pick one to override the detection.",
)

_auto_game_name: str | None = None


def _detect_game_name() -> str:
    global _auto_game_name
    if game_setting.value != "Auto":
        return game_setting.value
    if _auto_game_name is None:
        _auto_game_name = _auto_detect_game_name()
    return _auto_game_name


def _auto_detect_game_name() -> str:
    # mods_base reads the game executable name, which is the same signal used
    # below. Do not use the engine class name: both games run OakGameEngine.
    current: str | None = None
    try:
        from mods_base import Game

        game = Game.get_current()
        if game == Game.WL:
            current = "wl"
        elif game == Game.BL3:
            current = "bl3"
        else:
            _log(f"<game> mods_base reported an unexpected game: {game!r}")
    except Exception as e:
        _log(f"<game> mods_base Game lookup failed: {e!r}")

    # A positive Wonderlands result is reliable. mods_base reports
    # Borderlands 3 for an executable name it does not know, so check the
    # other signals before accepting Borderlands 3.
    if current == "wl":
        _log("<game> mods_base reports Tiny Tina's Wonderlands")
        return "Tiny Tina's Wonderlands"

    exe = os.path.basename(sys.executable or "").lower()
    _log(f"<game> executable name: {exe}")
    if "wonderlands" in exe:
        return "Tiny Tina's Wonderlands"
    if "borderlands3" in exe:
        return "Borderlands 3"

    # The running mod folder is independent of the executable name.
    try:
        from mods_base import MODS_DIR

        path = str(MODS_DIR).lower()
        if "wonderlands" in path:
            _log(f"<game> install folder is {MODS_DIR}")
            return "Tiny Tina's Wonderlands"
        if "borderlands" in path:
            _log(f"<game> install folder is {MODS_DIR}")
            return "Borderlands 3"
    except Exception as e:
        _log(f"<game> install folder lookup failed: {e!r}")

    if current == "bl3":
        _log("<game> mods_base reports Borderlands 3")
        return "Borderlands 3"

    _log("<game> couldn't detect the game, defaulting to Borderlands 3")
    return "Borderlands 3"


# Import after _detect_game_name exists: ap_menu uses it to keep the BL3-only
# pause-menu hooks off Wonderlands. This import also registers ap_status.
from . import ap_menu  # noqa: E402
from .ap_menu import ap_status  # noqa: E402

# mod_factory finds hook objects in this module's globals. Without these names
# the AP tab hooks are never enabled (the same reason area_locks hooks are
# imported above).
#
# The AP list replaces the Log tab. The per-frame OnTick hooks are left out:
# they never fired in game and ran for every Scaleform movie. The page's own
# events (selection changes fire right after it opens) re-apply the list.


CLIENT_VERSION = {"major": 0, "minor": 5, "build": 1, "class": "Version"}

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


@dataclass
class _ConnectionState:
    thread: threading.Thread | None = None
    stop_requested: bool = False
    game_name: str = "Borderlands 3"


_state = _ConnectionState()


class _WebSocketClosed(Exception):
    pass


class _PerMessageDeflate:

    def __init__(self, server_no_context_takeover: bool) -> None:
        self._reset_each_message = server_no_context_takeover
        self._decompressor = zlib.decompressobj(wbits=-15)

    def decompress(self, payload: bytes) -> bytes:
        data = self._decompressor.decompress(payload + b"\x00\x00\xff\xff")
        if self._reset_each_message:
            self._decompressor = zlib.decompressobj(wbits=-15)
        return data


def _recv_n(sock: socket.socket, leftover: list[bytes], n: int) -> bytes:
    while sum(len(b) for b in leftover) < n:
        chunk = sock.recv(4096)
        if not chunk:
            raise _WebSocketClosed("socket closed by peer")
        leftover.append(chunk)
    data = b"".join(leftover)
    result, rest = data[:n], data[n:]
    leftover.clear()
    if rest:
        leftover.append(rest)
    return result


def _ws_handshake(sock: socket.socket, host: str, port: int, path: str) -> tuple[list[bytes], "_PerMessageDeflate | None"]:
    key = base64.b64encode(os.urandom(16)).decode()
    request = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "Sec-WebSocket-Extensions: permessage-deflate; client_no_context_takeover; "
        "server_no_context_takeover\r\n"
        "\r\n"
    )
    sock.sendall(request.encode("ascii"))

    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            raise _WebSocketClosed("connection closed during handshake")
        buf += chunk
    header_data, _, leftover = buf.partition(b"\r\n\r\n")
    headers = header_data.decode("iso-8859-1", errors="replace")

    status_line = headers.split("\r\n", 1)[0]
    if " 101 " not in status_line:
        raise ConnectionError(f"handshake failed: {status_line}")

    expected_accept = base64.b64encode(
        hashlib.sha1((key + _WS_GUID).encode("ascii")).digest(),
    ).decode()
    if expected_accept not in headers:
        _log("Sec-WebSocket-Accept didn't match what was expected - continuing anyway.")

    deflate: _PerMessageDeflate | None = None
    for line in headers.split("\r\n"):
        name, _, value = line.partition(":")
        if name.strip().lower() == "sec-websocket-extensions" and "permessage-deflate" in value.lower():
            params = value.lower()
            deflate = _PerMessageDeflate(
                server_no_context_takeover="server_no_context_takeover" in params,
            )
            _log("Server accepted permessage-deflate compression.")
            break

    return ([leftover] if leftover else []), deflate


def _read_frame(sock: socket.socket, leftover: list[bytes]) -> tuple[bool, int, bytes, bool]:
    b1, b2 = _recv_n(sock, leftover, 2)
    fin = bool(b1 & 0x80)
    rsv1 = bool(b1 & 0x40)
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack(">H", _recv_n(sock, leftover, 2))[0]
    elif length == 127:
        length = struct.unpack(">Q", _recv_n(sock, leftover, 8))[0]
    mask_key = _recv_n(sock, leftover, 4) if masked else None
    payload = _recv_n(sock, leftover, length)
    if masked:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    return fin, opcode, payload, rsv1


def _read_message(
    sock: socket.socket,
    leftover: list[bytes],
    deflate: _PerMessageDeflate | None,
) -> tuple[int, bytes]:
    parts: list[bytes] = []
    message_opcode: int | None = None
    message_rsv1 = False
    while True:
        fin, opcode, payload, rsv1 = _read_frame(sock, leftover)
        if opcode == 0x8:
            raise _WebSocketClosed("server sent a close frame")
        if opcode == 0x9:
            send_frame(sock, payload, opcode=0xA)
            continue
        if opcode == 0xA:
            continue
        if opcode != 0x0:
            message_opcode = opcode
            message_rsv1 = rsv1
        parts.append(payload)
        if fin:
            full_payload = b"".join(parts)
            if message_rsv1 and deflate is not None:
                full_payload = deflate.decompress(full_payload)
            return message_opcode if message_opcode is not None else 0x1, full_payload


def _handle_packet(packet: dict, slot_name: str, password: str | None) -> None:
    cmd = packet.get("cmd")

    if cmd == "RoomInfo":
        version = packet.get("version", {})
        _log(
            f"<- RoomInfo (server version {version.get('major', '?')}."
            f"{version.get('minor', '?')}, seed={packet.get('seed_name', '?')})"
        )
        game_name = _state.game_name
        send_json({
            "cmd": "Connect",
            "password": password,
            "name": slot_name,
            "version": CLIENT_VERSION,
            "tags": ["AP"],
            "items_handling": 0b111,
            "uuid": uuid.getnode(),
            "game": game_name,
            "slot_data": True,
        })

    elif cmd == "Connected":
        _log(
            f"<- Connected as slot {packet.get('slot')} (team {packet.get('team')}), "
            f"{len(packet.get('missing_locations', []))} locations known"
        )
        _chat_module.set_own_slot(packet.get("slot"), packet.get("team"))
        slot_data = packet.get("slot_data")
        reset_goal_tracking()
        if isinstance(slot_data, dict):
            apply_slot_data(slot_data)
            apply_gun_slot_data(slot_data)
            apply_goal_slot_data(slot_data)
        else:
            _log("<- Connected without slot_data - area and gun locks are off")
            apply_slot_data(None)
            apply_gun_slot_data(None)
            apply_goal_slot_data(None)
        set_checked_locations(packet.get("checked_locations") or [])
        # Item ids alone do not carry names. Ask for the game's data package so
        # gun unlocks also work with seeds made before gun_items was added.
        send_json({"cmd": "GetDataPackage", "games": [_state.game_name]})

    elif cmd == "DataPackage":
        data = packet.get("data") or {}
        games = data.get("games") or {}
        game_data = games.get(_state.game_name) or {}
        names = game_data.get("item_name_to_id") or {}
        mapping: dict[int, str] = {}
        for name, code in names.items():
            try:
                mapping[int(code)] = name
            except (TypeError, ValueError):
                continue
        set_item_names(mapping)
        _log(f"<- DataPackage: {len(mapping)} item name(s) for {_state.game_name}")
        location_names = game_data.get("location_name_to_id") or {}
        if isinstance(location_names, dict) and location_names:
            register_location_names(location_names)
            _log(f"<- DataPackage: {len(location_names)} location name(s) for {_state.game_name}")

    elif cmd == "ConnectionRefused":
        _log(f"<- ConnectionRefused: {packet.get('errors')}")

    elif cmd == "ReceivedItems":
        items = packet.get("items", [])
        _log(f"<- ReceivedItems: {len(items)} item(s), starting at index {packet.get('index')}")
        for item in items:
            _log(
                f"     item id={item.get('item')} location={item.get('location')} "
                f"player={item.get('player')} flags={item.get('flags', 0)}"
            )
            gun_label = handle_gun_item_received(item.get("item"))
            area_label = handle_item_received(item.get("item"))
            for label in (gun_label, area_label):
                if label:
                    queue_item_message(label)

    elif cmd == "RoomUpdate":
        _log(f"<- RoomUpdate: {packet}")
        checked = packet.get("checked_locations")
        if isinstance(checked, list):
            add_checked_locations(checked)

    elif cmd == "PrintJSON":
        text = "".join(part.get("text", "") for part in packet.get("data", []))
        _log(f"<- PrintJSON: {text}")
        _chat_module.handle_print_json(packet, text)

    elif cmd == "Print":
        _log(f"<- Print: {packet.get('text')}")

    elif cmd == "InvalidPacket":
        _log(f"<- InvalidPacket ({packet.get('type')}): {packet.get('text')}")

    else:
        _log(f"<- {cmd}: {packet}")


def _connect_and_handshake(scheme: str, host: str, port: int, path: str) -> tuple[socket.socket, list[bytes], "_PerMessageDeflate | None"]:
    raw_sock = socket.create_connection((host, port), timeout=10)
    sock = raw_sock
    if scheme == "wss":
        if ssl is None:
            raw_sock.close()
            raise RuntimeError("the 'ssl' module isn't available, can't use wss://")
        ctx = ssl.create_default_context()
        sock = ctx.wrap_socket(raw_sock, server_hostname=host)

    sock.settimeout(10)
    try:
        leftover, deflate = _ws_handshake(sock, host, port, path)
    except Exception:
        sock.close()
        raise
    sock.settimeout(None)
    return sock, leftover, deflate


def _run_connection(address: str, slot_name: str, password: str | None) -> None:
    explicit_scheme = "://" in address
    parsed = urlparse(address if explicit_scheme else f"ws://{address}")
    host = parsed.hostname
    path = parsed.path or "/"

    if host is None:
        _log(f"Couldn't parse an address out of {address!r}.")
        return

    schemes_to_try = [parsed.scheme] if explicit_scheme else ["ws", "wss"]

    sock: socket.socket | None = None
    leftover: list[bytes] = []
    deflate: _PerMessageDeflate | None = None
    for scheme in schemes_to_try:
        port = parsed.port or (443 if scheme == "wss" else 80)
        _log(f"Trying {scheme}://{host}:{port}{path} as {slot_name!r} ...")
        try:
            sock, leftover, deflate = _connect_and_handshake(scheme, host, port, path)
            _log(f"Connected via {scheme}://, waiting for RoomInfo.")
            break
        except Exception as e:
            _log(f"{scheme}:// attempt failed: {e!r}")

    if sock is None:
        _log("Couldn't connect via ws:// or wss:// - giving up.")
        return

    register_active_socket(sock)

    try:
        while not _state.stop_requested:
            opcode, payload = _read_message(sock, leftover, deflate)
            if opcode != 0x1:
                continue
            for packet in json.loads(payload.decode("utf-8")):
                _handle_packet(packet, slot_name, password)
    except _WebSocketClosed:
        _log("Connection closed.")
    except Exception as e:
        _log(f"Connection error: {e!r}")
    finally:
        clear_active_socket()
        try:
            sock.close()
        except OSError:
            pass
        _log("Disconnected.")


@command(description="Connect to an Archipelago server (logging only, no game hooks yet)")
def ap_connect(args: argparse.Namespace) -> None:
    if _state.thread and _state.thread.is_alive():
        _log("Already connected or connecting - run ap_disconnect first.")
        return

    _state.stop_requested = False
    _state.game_name = _detect_game_name()
    _log(f"<game> connecting as {_state.game_name!r}")
    _chat_module.reset_chat_state()
    reset_for_connection()
    reset_gun_locks()
    reset_goal_tracking()
    _load_locations()  # pick up the right file if the Game setting changed
    _state.thread = threading.Thread(
        target=_run_connection,
        args=(args.address, args.slot_name, args.password),
        name="ArchipelagoConnection",
        daemon=True,
    )
    _state.thread.start()


ap_connect.add_argument("address", help="Server address, e.g. archipelago.gg:38281 or wss://archipelago.gg:38281")
ap_connect.add_argument("slot_name", help="Your slot name")
ap_connect.add_argument("password", nargs="?", default=None, help="Room password, if any")


@command(description="Disconnect from the Archipelago server")
def ap_disconnect(args: argparse.Namespace) -> None:
    if not (_state.thread and _state.thread.is_alive()):
        _log("Not connected.")
        return
    _state.stop_requested = True
    sock = get_active_socket()
    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass
    _log("Disconnect requested.")


@command(description="Show a test HUD notification")
def ap_hud_test(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    queue_item_message("HUD test")
    _log("<notify> queued a test HUD message")


@command(description="Reload the locations file for the current game without restarting")
def ap_reload_locations(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    _load_locations()


def _load_locations() -> None:
    # locations_wonderlands.json or locations_bl3.json, by detected game
    load_location_ids(_detect_game_name())


_load_locations()

mod = build_mod(options=[game_setting])

# Enable each travel hook alone so a bad path cannot stop the mod from
# loading; the log names any path that does not resolve.
if mod.is_enabled:
    _area_hooks = [
        _area_locks_module._on_travel_to_station,
        _area_locks_module._on_fast_travel_to_station,
        _area_locks_module._on_activate_level_travel,
    ]
    # The extra travel paths (URL map loads, game mode travel, map menu) are
    # for Borderlands 3. Wonderlands keeps the station hooks only.
    if "wonderlands" not in _detect_game_name().lower():
        _area_hooks.extend(
            (
                _area_locks_module._on_client_travel,
                _area_locks_module._on_client_travel_internal,
                _area_locks_module._on_can_travel_to_station,
                _area_locks_module._on_prepare_travel_to_station,
                _area_locks_module._on_travel_to_station_timer,
                _area_locks_module._on_map_menu_level_clicked,
                _area_locks_module._on_map_menu_station_clicked,
                _area_locks_module._on_server_on_planet_selected,
                _area_locks_module._on_can_travel_through_stations,
                _area_locks_module._on_local_travel,
                _area_locks_module._on_travel_countdown_rep,
            )
        )
    for _area_hook in _area_hooks:
        try:
            _area_hook.enable()
            if _area_hook.get_active_count() < len(_area_hook.hook_funcs):
                _names = ", ".join(_f for _f, _k in _area_hook.hook_funcs)
                _log(f"<area> hook not enabled: {_names}")
        except Exception as _e:
            _log(f"<area> hook not enabled: {_e!r}")

