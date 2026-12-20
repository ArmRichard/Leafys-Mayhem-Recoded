"""Bridge between Archipelago chat and the Borderlands 3 text chat.

Chat lines from other players and from the server are added to the game
text chat log. A message the player types in the game text chat goes to
the Archipelago server as a Say packet. The bridge is for Borderlands 3
only.

The game has no reflected function that adds a chat line as a system
message. The mod writes the lines into the text field that shows the chat
log, shows the chat feed itself, and a hook on the game's log refresh
(OnTextLogChanged) adds the lines again each time the game rebuilds the
log from its chat buffer. The mod does not call OnTextLogChanged itself:
the game plays the incoming chat notification from that event.
"""

from __future__ import annotations

import argparse
import re
import threading
import time

import unrealsdk
from unrealsdk.hooks import Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from mods_base import ENGINE, command, hook

from .chat_probe import probe_buffer, probe_ui
from .utils import log, send_json

_CHAT_PREFIX = "[AP] "
# PrintJSON types that belong in the text chat. CommandResult carries the
# answer to a command typed in the game chat (for example !hint).
_CHAT_PRINT_TYPES = ("Chat", "ServerChat", "CommandResult")
# One short line reads best in the game chat window.
_MAX_CHAT_CHARS = 240
_MAX_PENDING = 50
# Archipelago lines stay in the chat log until this many newer ones replace them.
_MAX_RECENT = 30
_MAX_MENU_LINES = 500
_UI_CLASSES = ("GFxPCTextChatWidget", "GFxPCTextChatMenu")
_CLIP_NAME = "TextChatLogClip"
_FEED_NAME = "TextChatFeedClip"
_MARKUP_TAGS = ("<font", "<br", "<b>", "<i>", "<u>", "<a ", "<img", "<span", "<p ")
_TAG_RE = re.compile(r"<[^>]*>")
# How long the chat feed stays on screen, unless the game reports its own
# hide delay (SecondsUntilHide).
_SHOW_SECONDS = 8.0
# How often to put the lines back while the chat feed is on screen.
_VERIFY_EVERY = 0.15

_pending: list[str] = []
_pending_lock = threading.Lock()
# Lines already added to the chat log: (plain game line they followed, line).
# The anchor is None when no game chat line had arrived yet. Game thread only.
_recent: list[tuple[str | None, str]] = []
# Plain text of the game chat lines seen so far, oldest first.
_game_log: list[str] = []
# What was written to each chat field last: (member, game-only lines, text).
_ui_last: dict[str, tuple[str, list[str], str]] = {}
_own_slot: int | None = None
_own_team: int | None = None
_chat_supported: bool | None = None
_arg_error_logged = False
_handler_error_logged = False
_set_error_logged = False
_no_readback_logged = False
_no_ui_logged = False
_layout_logged = False
_verify_until = 0.0
_verify_last = 0.0
# One-shot probe steps: (monotonic due time, step name).
_probe_queue: list[tuple[float, str]] = []
_probe_suppress_say = False
# Chat UI key -> {"widget"/"feed"/"clip": was visible before the mod showed it}.
_shown_state: dict[str, dict[str, bool]] = {}


def _chat_is_supported() -> bool:
    """The text chat bridge is for Borderlands 3 only."""
    global _chat_supported
    if _chat_supported is None:
        try:
            from . import _detect_game_name

            _chat_supported = "wonderlands" not in _detect_game_name().lower()
        except Exception:
            _chat_supported = True
    return _chat_supported


def reset_chat_state() -> None:
    """Clear chat state before a new server connection."""
    global _own_slot, _own_team, _chat_supported, _verify_until
    _restore_all_chat_uis()
    _own_slot = None
    _own_team = None
    _chat_supported = None
    _verify_until = 0.0
    with _pending_lock:
        _pending.clear()
    _recent.clear()
    _game_log.clear()
    _ui_last.clear()
    _probe_queue.clear()


def set_own_slot(slot: object, team: object) -> None:
    """Remember this client's slot and team, to drop our own chat echo."""
    global _own_slot, _own_team
    _own_slot = slot if isinstance(slot, int) and not isinstance(slot, bool) else None
    _own_team = team if isinstance(team, int) and not isinstance(team, bool) else None


def _clean_chat_text(text: str) -> str:
    text = " ".join(str(text).split())
    if len(text) > _MAX_CHAT_CHARS:
        text = text[: _MAX_CHAT_CHARS - 3].rstrip() + "..."
    return text


def _enqueue_clean(text: str) -> str | None:
    """Clean and queue one line. Return the line, or None if it was empty."""
    line = _clean_chat_text(text)
    if not line:
        return None
    with _pending_lock:
        _pending.append(line)
        # A broken chat path must not grow this list forever.
        if len(_pending) > _MAX_PENDING:
            del _pending[:-_MAX_PENDING]
    return line


def queue_chat_message(text: str) -> None:
    """Add one line for the game text chat. Safe to call from any thread."""
    _enqueue_clean(text)


def _print_json_text(packet: dict) -> str:
    data = packet.get("data")
    if isinstance(data, list):
        return "".join(
            str(part.get("text", "")) for part in data if isinstance(part, dict)
        )
    return str(packet.get("message") or "")


def handle_print_json(packet: dict, text: str | None = None) -> bool:
    """Queue a server chat line for the game text chat. Return True if queued."""
    if not _chat_is_supported():
        return False
    kind = str(packet.get("type") or "")
    if kind not in _CHAT_PRINT_TYPES:
        return False
    if kind == "Chat" and _own_slot is not None:
        # The server sends our own Say back. The game already showed it.
        if packet.get("slot") == _own_slot and packet.get("team") == _own_team:
            return False
    if text is None:
        text = _print_json_text(packet)
    if not str(text).strip():
        return False
    line = _enqueue_clean(_CHAT_PREFIX + str(text))
    if line is None:
        return False
    log(f"<chat> queued for the game text chat: {line!r}")
    return True


def _class_name(obj: object) -> str:
    try:
        return str(obj.Class.Name)
    except Exception:
        return ""


def _clip_field(ui: object) -> object | None:
    """The text field that shows the chat log on a HUD widget or chat menu."""
    try:
        return getattr(ui, _CLIP_NAME)
    except Exception:
        return None


def _feed_clip(ui: object) -> object | None:
    """The feed clip around the chat log on the HUD chat widget."""
    try:
        return getattr(ui, _FEED_NAME)
    except Exception:
        return None


def _live_chat_uis() -> list[object]:
    """Every live chat HUD widget and chat menu object."""
    result: list[object] = []
    seen: set[str] = set()
    for class_name in _UI_CLASSES:
        try:
            objects = unrealsdk.find_all(class_name, False)
        except Exception:
            continue
        for obj in objects:
            try:
                key = str(obj)
            except Exception:
                continue
            if key == "None" or "Default__" in key or key in seen:
                continue
            seen.add(key)
            result.append(obj)
    return result


def _chat_buffer() -> object | None:
    """The game's chat buffer object (UGFxPCTextChatBuffer)."""
    for getter in (
        lambda: ENGINE.GameViewport.GameInstance.PCTextChatBuffer,
        lambda: ENGINE.GameViewport.World.OwningGameInstance.PCTextChatBuffer,
    ):
        try:
            value = getter()
        except Exception:
            continue
        if value is not None:
            return value
    return None


def _max_lines(ui: object) -> int:
    try:
        value = int(ui.MaxLinesShown)
    except Exception:
        return 0
    return value if value > 0 else 0


def _member_text(field: object, member: str) -> str:
    try:
        value = field.GetMemberValue(member)
    except Exception:
        return ""
    return str(getattr(value, "AsString", "") or "")


def _string_kinds() -> list[int]:
    """The engine's StringW then String Scaleform value types."""
    kinds: list[int] = []
    for enum_name in ("EASType", "ScaleformUI.EASType"):
        try:
            enum = unrealsdk.find_enum(enum_name)
        except Exception:
            continue
        for name in ("StringW", "String"):
            try:
                value = int(getattr(enum, name))
            except Exception:
                continue
            if value not in kinds:
                kinds.append(value)
        break
    return kinds or [6, 5]


def _string_values(text: str):
    """Yield Scaleform string values for text: StringW first, then String."""
    for kind in _string_kinds():
        try:
            yield unrealsdk.make_struct("ASValue", ASType=kind, AsString=text)
        except Exception:
            continue


def _set_member_text(
    field: object, member: str, text: str, probe: str
) -> tuple[bool, bool]:
    """Write a Scaleform text member. Return (wrote, readback_matched)."""
    global _set_error_logged, _no_readback_logged
    wrote = False
    for value in _string_values(text):
        try:
            field.SetMemberValue(member, value)
        except Exception as e:
            if not _set_error_logged:
                _set_error_logged = True
                log(f"<chat> could not set the chat text field: {e!r}")
            continue
        wrote = True
        for check_member in (member, "text", "htmlText"):
            if probe and probe in _member_text(field, check_member):
                return True, True
    if wrote and not _no_readback_logged:
        _no_readback_logged = True
        log("<chat> set the chat text, but the field did not read it back")
    return wrote, False


def _set_movie_text(ui: object, member: str, text: str) -> bool:
    """Write a chat text member through the movie, for clips that read back empty."""
    global _set_error_logged
    wrote = False
    for value in _string_values(text):
        try:
            ui.SetVariableValue(_CLIP_NAME, member, value)
            wrote = True
        except Exception as e:
            if not _set_error_logged:
                _set_error_logged = True
                log(f"<chat> could not set the chat text variable: {e!r}")
            break
    return wrote


def _escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _plain(line: str) -> str:
    return (
        _TAG_RE.sub("", line)
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&amp;", "&")
    )


def _has_markup(html: str) -> bool:
    low = html.lower()
    return any(tag in low for tag in _MARKUP_TAGS)


def _separator(member: str) -> str:
    return "<br>" if member == "htmlText" else "\n"


def _field_members(field: object) -> list[tuple[str, str]]:
    """The chat log text members to try, best first, with their text.

    HTML goes first when the game filled it with markup, so name colors stay.
    """
    text = _member_text(field, "text")
    html = _member_text(field, "htmlText")
    if html and (_has_markup(html) or not text):
        return [("htmlText", html), ("text", text)]
    if text:
        return [("text", text), ("htmlText", html)]
    if html:
        return [("htmlText", html), ("text", text)]
    return [("text", ""), ("htmlText", "")]


def _base_lines(key: str, member: str, raw: str, sep: str) -> list[str]:
    """The game-only lines in a field, without the lines this mod added."""
    last = _ui_last.get(key)
    if last is not None and last[0] == member:
        _m, last_base, last_combined = last
        if raw == last_combined:
            return list(last_base)
        if last_combined and raw.startswith(last_combined):
            tail = raw[len(last_combined):]
            if tail.startswith(sep):
                tail = tail[len(sep):]
            return list(last_base) + (tail.split(sep) if tail else [])
    return raw.split(sep) if raw else []


def _merge_game_log(base_lines: list[str]) -> None:
    """Add the game chat lines of a field to the known game chat log."""
    plain_new = [_plain(line) for line in base_lines]
    if not plain_new:
        return
    if not _game_log:
        _game_log.extend(plain_new)
    elif len(plain_new) <= len(_game_log) and _game_log[-len(plain_new):] == plain_new:
        return
    elif len(plain_new) <= len(_game_log) and _game_log[:len(plain_new)] == plain_new:
        return
    else:
        overlap = 0
        for size in range(min(len(_game_log), len(plain_new)), 0, -1):
            if _game_log[-size:] == plain_new[:size]:
                overlap = size
                break
        if overlap:
            _game_log.extend(plain_new[overlap:])
        else:
            _game_log[:] = plain_new
    del _game_log[:-_MAX_MENU_LINES]


def _anchor_place(anchor: str | None, plain_base: list[str]) -> int:
    """Where a line that followed anchor goes among the field's game lines."""
    if anchor is None:
        return 0
    for index in range(len(plain_base) - 1, -1, -1):
        if plain_base[index] == anchor:
            return index + 1
    count = len(plain_base)
    for index in range(len(_game_log) - 1, -1, -1):
        if _game_log[index] != anchor:
            continue
        if count and len(_game_log) >= count and _game_log[-count:] == plain_base:
            return 0 if index < len(_game_log) - count else count
        if count and len(_game_log) >= count and _game_log[:count] == plain_base:
            return count
        break
    return 0


def _merged_lines(base_lines: list[str], member: str) -> list[str]:
    """Put the Archipelago lines back after the game line they followed."""
    plain_base = [_plain(line) for line in base_lines]
    places: list[list[str]] = [[] for _ in range(len(base_lines) + 1)]
    for anchor, line in _recent:
        text = _escape_html(line) if member == "htmlText" else line
        places[_anchor_place(anchor, plain_base)].append(text)
    merged: list[str] = []
    for index, game_line in enumerate(base_lines):
        merged.extend(places[index])
        merged.append(game_line)
    merged.extend(places[len(base_lines)])
    return merged


def _learn_game_log(ui: object) -> None:
    """Read a chat field without writing, to learn its game chat lines."""
    field = _clip_field(ui)
    if field is None:
        return
    member, raw = _field_members(field)[0]
    sep = _separator(member)
    _merge_game_log(_base_lines(str(ui), member, raw, sep))


def _log_layout(ui: object, member: str, limit: int, base_lines: list[str]) -> None:
    global _layout_logged
    if _layout_logged:
        return
    _layout_logged = True
    sep = _separator(member)
    log(
        f"<chat> chat log {_class_name(ui)}: member={member}, "
        f"max_lines={limit}, base={sep.join(base_lines)[:300]!r}"
    )


def _apply_overlay_to_ui(ui: object, force: bool = True) -> bool:
    """Add the recent Archipelago lines to one chat log text field.

    With force=False (the hold tick), a field that reads back empty is not
    written again while the last write already holds the same text.
    """
    field = _clip_field(ui)
    if field is None:
        return False
    key = str(ui)
    class_low = _class_name(ui).lower()
    limit = _max_lines(ui) if "widget" in class_low else _MAX_MENU_LINES
    last = _ui_last.get(key)
    plans: list[tuple[str, list[str], str]] = []
    for member, raw in _field_members(field):
        sep = _separator(member)
        base_lines = _base_lines(key, member, raw, sep)
        _merge_game_log(base_lines)
        if not _recent:
            _ui_last.pop(key, None)
            return False
        merged = _merged_lines(base_lines, member)
        if limit and len(merged) > limit:
            merged = merged[-limit:]
        combined = sep.join(merged)
        if raw == combined:
            _ui_last[key] = (member, base_lines, combined)
            return True
        plans.append((member, base_lines, combined))
    fallback: tuple[str, list[str], str] | None = None
    for member, base_lines, combined in plans:
        if (
            not force
            and last is not None
            and last[0] == member
            and last[2] == combined
            and not _member_text(field, "text")
            and not _member_text(field, "htmlText")
        ):
            return True
        probe = _escape_html(_recent[-1][1]) if member == "htmlText" else _recent[-1][1]
        wrote, confirmed = _set_member_text(field, member, combined, probe)
        if not wrote:
            continue
        _ui_last[key] = (member, base_lines, combined)
        if confirmed:
            _log_layout(ui, member, limit, base_lines)
            return True
        # Nothing reads back: keep this first write and skip the other member.
        fallback = (member, base_lines, combined)
        break
    if fallback is not None:
        member, base_lines, combined = fallback
        # The clip wrapper returns no text in game, so also try the movie path.
        _set_movie_text(ui, member, combined)
        _log_layout(ui, member, limit, base_lines)
        return True
    return False


def _visible_of(obj: object) -> bool | None:
    """The object's visibility, or None when it cannot be read."""
    for name in ("IsVisible", "GetVisible"):
        try:
            value = getattr(obj, name)
        except Exception:
            continue
        try:
            return bool(value())
        except Exception:
            return None
    return None


def _show_chat_ui(ui: object) -> None:
    """Show the chat widget, feed clip and text field; remember what was hidden.

    The game keeps the whole chat widget (the movie) invisible until its
    own chat message arrives, so showing only the clips is not enough.
    """
    state = _shown_state.setdefault(str(ui), {})
    for label, obj in (
        ("widget", ui),
        ("feed", _feed_clip(ui)),
        ("clip", _clip_field(ui)),
    ):
        if obj is None:
            continue
        if label not in state:
            # True means the object was visible before the mod showed it.
            state[label] = _visible_of(obj) is not False
        try:
            obj.SetVisible(True)
        except Exception:
            pass


def _restore_chat_ui(ui: object) -> None:
    """Hide again the chat objects the mod showed."""
    state = _shown_state.pop(str(ui), None)
    if state is None:
        return
    for label, obj in (
        ("widget", ui),
        ("feed", _feed_clip(ui)),
        ("clip", _clip_field(ui)),
    ):
        if obj is None or state.get(label, True):
            continue
        try:
            obj.SetVisible(False)
        except Exception:
            pass


def _restore_all_chat_uis() -> None:
    """Restore visibility on every chat UI the mod showed."""
    if not _shown_state:
        return
    live = {str(ui): ui for ui in _live_chat_uis()}
    for key in list(_shown_state):
        ui = live.get(key)
        if ui is None:
            _shown_state.pop(key, None)
        else:
            _restore_chat_ui(ui)


def _show_seconds(uis: list[object]) -> float:
    """How long the chat feed stays on screen, from the game's hide delay."""
    for ui in uis:
        try:
            value = float(ui.SecondsUntilHide)
        except Exception:
            continue
        if 2.0 <= value <= 60.0:
            return value
    return _SHOW_SECONDS


def _apply_overlay_to_trigger(obj: object) -> None:
    """Add the Archipelago lines after the game refreshes the chat log."""
    if not _chat_is_supported() or not _recent:
        return
    if _clip_field(obj) is not None:
        _apply_overlay_to_ui(obj)
        return
    for ui in _live_chat_uis():
        _apply_overlay_to_ui(ui)


@hook("/Script/OakGame.GFxPCTextChatWidget:OnTextLogChanged", Type.POST)
@hook("/Script/OakGame.GFxPCTextChatMenu:OnTextLogChanged", Type.POST)
@hook("/Script/OakGame.OakPlayerController:OnTextChatLogChanged", Type.POST)
def _on_chat_log_changed(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
) -> None:
    """Keep the Archipelago lines in the chat log when the game rebuilds it."""
    global _handler_error_logged, _verify_until
    if not _chat_is_supported() or not _recent:
        return None
    try:
        if "widget" in _class_name(obj).lower():
            _verify_until = max(_verify_until, time.monotonic() + _show_seconds([obj]))
        _apply_overlay_to_trigger(obj)
    except Exception as e:
        if not _handler_error_logged:
            _handler_error_logged = True
            log(f"<chat> chat log refresh hook failed: {e!r}")
    return None


def _refresh_game_chat(uis: list[object]) -> None:
    """Show the HUD chat widget for the lines the mod added.

    The mod does not call OnTextLogChanged here: the game plays the
    incoming chat notification from that event, and the game rebuilds the
    log from its empty chat buffer, which removes the added lines.
    """
    for ui in uis:
        if "widget" in _class_name(ui).lower():
            _show_chat_ui(ui)


def flush_chat_messages() -> None:
    """Add queued chat lines to the game text chat. Call from the game thread."""
    if not _chat_is_supported():
        return
    global _no_ui_logged, _verify_until, _verify_last
    now = time.monotonic()
    _run_probe_steps(now)
    with _pending_lock:
        has_pending = bool(_pending)
    if has_pending:
        uis = _live_chat_uis()
        if not uis:
            if not _no_ui_logged:
                _no_ui_logged = True
                log("<chat> no text chat window is loaded yet - waiting")
            return
        # Learn the latest game chat lines before placing the new lines.
        for ui in uis:
            _learn_game_log(ui)
        anchor = _game_log[-1] if _game_log else None
        with _pending_lock:
            lines = list(_pending)
            _pending.clear()
        for line in lines:
            _recent.append((anchor, line))
        del _recent[:-_MAX_RECENT]
        _refresh_game_chat(uis)
        for ui in uis:
            _apply_overlay_to_ui(ui)
        log(f"<chat> added {len(lines)} line(s) to the game text chat: {lines[-1]!r}")
        _no_ui_logged = False
        _verify_until = max(_verify_until, now + _show_seconds(uis))
        _verify_last = now
        return
    if _verify_until:
        if now < _verify_until:
            if now - _verify_last >= _VERIFY_EVERY:
                _verify_last = now
                for ui in _live_chat_uis():
                    if "widget" in _class_name(ui).lower():
                        _show_chat_ui(ui)
                    _apply_overlay_to_ui(ui, force=False)
        else:
            _verify_until = 0.0
            _restore_all_chat_uis()


@hook("/Script/OakGame.OakPlayerController:TextChat", Type.PRE)
def _on_text_chat(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
) -> None:
    """Send a message typed in the game text chat to the Archipelago server."""
    global _arg_error_logged
    if not _chat_is_supported():
        return None
    if _probe_suppress_say:
        log("<chat> probe chat line not sent to Archipelago")
        return None
    msg: str | None = None
    last_error: Exception | None = None
    for name in ("Msg", "Message", "Text"):
        try:
            value = getattr(args, name)
        except Exception as e:
            last_error = e
            continue
        if value is not None:
            msg = str(value)
            break
    if msg is None:
        if not _arg_error_logged:
            _arg_error_logged = True
            log(f"<chat> could not read the TextChat message: {last_error!r}")
        return None
    msg = msg.strip()
    if not msg:
        return None
    log(f"<chat> player chat: {msg!r}")
    if send_json({"cmd": "Say", "text": msg}):
        log("<chat> sent to Archipelago")
    else:
        log("<chat> not connected - message not sent")
    return None


@command(description="Show a test message in the Borderlands 3 text chat")
def ap_chat_test(args: argparse.Namespace) -> None:
    if not _chat_is_supported():
        log("<chat> the text chat bridge is Borderlands 3 only")
        return
    words = [str(word) for word in (getattr(args, "text", None) or [])]
    text = " ".join(words).strip() or "Hello from Archipelago"
    queue_chat_message(_CHAT_PREFIX + text)
    log(f"<chat> queued test message: {text!r}")


ap_chat_test.add_argument(
    "text",
    nargs="*",
    help="words to show (default: Hello from Archipelago)",
)


def _run_probe_steps(now: float) -> None:
    """Run the timed steps of ap_chat_probe on the game thread."""
    global _probe_suppress_say
    while _probe_queue and now >= _probe_queue[0][0]:
        _due, step = _probe_queue.pop(0)
        if step == "game-chat":
            probe_buffer("game-before", True)
            try:
                from mods_base import get_pc

                pc = get_pc(possibly_loading=True)
            except Exception as e:
                pc = None
                log(f"<chat probe> get_pc failed: {e!r}")
            if pc is None:
                log("<chat probe> no player controller for the game chat step")
                continue
            _probe_suppress_say = True
            try:
                pc.TextChat("AP probe line")
                log("<chat probe> called pc.TextChat('AP probe line')")
            except Exception as e:
                log(f"<chat probe> pc.TextChat failed: {e!r}")
            finally:
                _probe_suppress_say = False
            probe_buffer("game-after", True)
            probe_ui("game-after")
        elif step == "end":
            probe_ui("end")
            probe_buffer("end")
            log("<chat probe> done")
        else:
            probe_buffer(step, step.startswith("game+"))
            probe_ui(step)


@command(description="Dump the live Borderlands 3 text chat objects and chat buffer for diagnosis")
def ap_chat_probe(args: argparse.Namespace) -> None:  # noqa: ARG001 - command signature
    if not _chat_is_supported():
        log("<chat> the text chat bridge is Borderlands 3 only")
        return
    now = time.monotonic()
    log("<chat probe> start")
    probe_buffer("before", True)
    probe_ui("before")
    # First the mod's own path: show the chat widget and add one line.
    queue_chat_message(_CHAT_PREFIX + "chat probe overlay")
    log("<chat probe> queued the overlay test line")
    steps = [
        (now + 0.8, "overlay+0.8"),
        (now + 1.8, "overlay+1.8"),
        (now + 2.6, "game-chat"),
        (now + 3.6, "game+1.0"),
        (now + 5.0, "game+2.4"),
        (now + 6.5, "end"),
    ]
    # A second probe run replaces the steps of an older one.
    _probe_queue[:] = sorted(steps)
