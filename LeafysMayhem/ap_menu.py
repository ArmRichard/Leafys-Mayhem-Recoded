"""Borderlands 3 pause-menu AP tab: replaces the Log page with the unlock list."""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING, Any

import unrealsdk
from mods_base import Game, command, hook
from unrealsdk.hooks import Block, Type

from . import area_locks, locks
from .utils import log

if TYPE_CHECKING:
    from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct


def _bl3_ui_enabled() -> bool:
    """Use the mod's own game detection, not only mods_base."""
    try:
        from . import _detect_game_name

        return "wonderlands" not in _detect_game_name().lower()
    except Exception as e:
        log(f"<ap_tab> game detection failed: {e!r}")
        try:
            return Game.get_current() == Game.BL3
        except Exception:
            return False


IS_BL3 = _bl3_ui_enabled()
log(f"<ap_tab> BL3 UI hooks {'on' if IS_BL3 else 'off'}")

# The dialog box is part of the SDK's BL3 Mod Menu. Wonderlands does not have it.
try:
    from bl3_mod_menu import DialogBox, DialogBoxChoice
except Exception:
    DialogBox = None
    DialogBoxChoice = None

try:
    from ui_utils import show_modal_tutorial_message
except Exception:
    show_modal_tutorial_message = None

# Enough lines to read easily, few enough to fit the dialog box.
PAGE_LINES = 12
_nav_ids_logged = False
_rename_done = False
_rename_error_logged = False
_shown_for_log = False
_hook_seen: set[str] = set()
_page_log_seen: set[str] = set()
_page_applied = False
_page_fail_count = 0
_fields_dumped = False
_applying = False
_tick_apply_left = 0
_tick_count = 0


def status_lines() -> list[str]:
    """Build the AP status text: maps first, then gun unlocks."""
    open_areas, locked_areas = area_locks.area_status()
    state = "on" if area_locks.area_locks_enabled() else "off"
    lines = [
        f"Area locks: {state} ({len(open_areas)} open, {len(locked_areas)} locked, "
        f"{area_locks.area_item_count()} area item(s) in seed)",
        "",
        f"LOCKED MAPS ({len(locked_areas)}):",
    ]
    lines.extend(f"- {name}" for name in locked_areas or ["none"])
    lines.extend(["", f"OPEN MAPS ({len(open_areas)}):"])
    lines.extend(f"- {name}" for name in open_areas or ["none"])
    lines.append("")
    lines.extend(locks.gun_status_lines())
    return lines


def page_lines() -> list[str]:
    """Build the text that replaces the mission page."""
    open_areas, locked_areas = area_locks.area_status()
    state = "ON" if area_locks.area_locks_enabled() else "OFF"
    lines = [
        f"AREA LOCKS: {state}",
        f"{len(open_areas)} open, {len(locked_areas)} locked, "
        f"{area_locks.area_item_count()} area item(s) in seed",
        "",
        f"LOCKED MAPS ({len(locked_areas)}):",
    ]
    lines.extend(f"- {name}" for name in locked_areas or ["none"])
    lines.extend(["", f"OPEN MAPS ({len(open_areas)}):"])
    lines.extend(f"- {name}" for name in open_areas or ["none"])
    lines.extend(["", *locks.gun_status_lines()])
    return lines


def _show_fallback(header: str, body: str) -> None:
    if show_modal_tutorial_message is not None:
        try:
            show_modal_tutorial_message(header, body)
            return
        except Exception as e:
            log(f"<ap_tab> tutorial message failed: {e!r}")
    log(f"<ap_tab> {header}:\n{body}")


def _on_choice(choice: Any, page: int) -> None:
    global _shown_for_log
    if str(getattr(choice, "action", "")).lower() == "next":
        show_status(page + 1)
    else:
        # Let the AP tab click open the list again after Close.
        _shown_for_log = False


def show_status(page: int = 0) -> None:
    """Show one page of the AP unlock list in the dialog box."""
    lines = status_lines()
    pages = [lines[i:i + PAGE_LINES] for i in range(0, len(lines), PAGE_LINES)]
    if not pages:
        pages = [["No Archipelago data yet."]]
    page = max(0, min(page, len(pages) - 1))
    header = f"Archipelago {page + 1}/{len(pages)}"
    body = "\n".join(pages[page])
    log(f"<ap_tab> {header}")

    if DialogBox is None or DialogBoxChoice is None:
        _show_fallback(header, body)
        return

    choices = []
    if page + 1 < len(pages):
        choices.append(DialogBoxChoice("Next", action="next"))
    choices.append(DialogBoxChoice("Close", action="close"))
    box = DialogBox(header=header, body=body, choices=choices, dont_show=True)
    box.on_press = lambda choice: _on_choice(choice, page)
    box.show()


@command(description="Show the Archipelago unlock list (same as the AP tab)")
def ap_status(args: argparse.Namespace) -> None:
    try:
        page = int(getattr(args, "page", 1) or 1)
    except (TypeError, ValueError):
        page = 1
    show_status(max(0, page - 1))


ap_status.add_argument(
    "page",
    nargs="?",
    type=int,
    default=1,
    help="page number, default 1",
)


@command(description="Put the Archipelago list on the open pause-menu Log page")
def ap_page(args: argparse.Namespace) -> None:  # noqa: ARG001 - command signature
    _rename_pause_tabs()
    _request_tick_apply(reset=True)
    if _apply_ap_page(force=True):
        log("<ap_page> AP page applied by command")
    else:
        log("<ap_page> could not apply the AP page - open the pause menu on Log")


def _page_log(name: str) -> None:
    if name in _page_log_seen:
        return
    _page_log_seen.add(name)
    log(f"<ap_page> {name}")


def _as_value(text: str, kind: int = 5) -> Any:
    """Build a Scaleform string value for SetMemberValue."""
    return unrealsdk.make_struct("ASValue", ASType=kind, AsString=text)


def _read_field_text(field: object) -> tuple[str, str, Any]:
    """The visible text, its member, and the Scaleform type."""
    for member in ("text", "htmlText"):
        try:
            value = field.GetMemberValue(member)
        except Exception:
            continue
        text = str(getattr(value, "AsString", "") or "")
        if text:
            return text, member, getattr(value, "ASType", None)
    return "", "", None


def _text_matches(got: str, text: str) -> bool:
    if got == text:
        return True
    probe = text.splitlines()[0][:20] if text else ""
    return bool(probe and probe in got)


def _string_kinds() -> list[tuple[int, str]]:
    """The engine's StringW then String values."""
    kinds: list[tuple[int, str]] = []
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
            if all(value != kind for kind, _ in kinds):
                kinds.append((value, name))
        break
    if not kinds:
        kinds = [(6, "StringW"), (5, "String")]
    return kinds


def _set_field_text(field: object, text: str, must_read: bool = True) -> bool:
    """Set a GbxTextField text member and prove it with a readback.

    The field has no SetText function. Its text is a Scaleform member.
    Send StringW first: the narrow string type does not set these fields.
    The log panel shows the text while its member can read back empty, so
    the body page accepts a set that did not throw.
    """
    if field is None:
        return False
    for kind, kind_name in _string_kinds():
        try:
            value = _as_value(text, kind)
        except Exception:
            continue
        for member in ("text", "htmlText"):
            try:
                field.SetMemberValue(member, value)
            except Exception:
                continue
            got, _, _ = _read_field_text(field)
            if _text_matches(got, text):
                _page_log(f"text set with {member} {kind_name}")
                return True
            if not must_read:
                _page_log(f"text set with {member} {kind_name} (no readback)")
                return True
    got, _, _ = _read_field_text(field)
    _page_log(f"text not set or readback {got!r}")
    return False


def _set_visible(obj: object, name: str, visible: bool) -> None:
    try:
        widget = getattr(obj, name)
    except Exception:
        return
    if widget is None:
        return
    try:
        widget.SetVisible(visible)
    except Exception as e:
        _page_log(f"{name}: visibility change failed ({e!r})")


def _is_visible(obj: object) -> bool:
    for name in ("IsVisible", "GetVisible"):
        try:
            return bool(getattr(obj, name)())
        except Exception:
            continue
    return True


def _status_menu_visible() -> bool:
    try:
        menus = list(unrealsdk.find_all("GFxStatusMenu", False))
    except Exception:
        return False
    for menu in menus:
        if "Default__" in str(menu):
            continue
        if _is_visible(menu):
            return True
    return False


def _description_candidates(menu: object) -> list[object]:
    """Find the live description panels, mission panel first.

    The mission panel has no description text field on the live game build.
    The audio log panel uses the same class and does have one, so try it too.
    """
    result: list[object] = []
    seen: set[str] = set()

    def add(panel: object) -> None:
        if panel is None:
            return
        try:
            key = str(panel)
        except Exception:
            return
        if key == "None" or "Default__" in key or key in seen:
            return
        seen.add(key)
        result.append(panel)

    try:
        add(menu.MissionDescriptionBoxClip)
    except Exception:
        pass

    try:
        add(menu.LogDescriptionBoxClip)
    except Exception:
        pass

    try:
        panels = list(unrealsdk.find_all("GFxMissionLogDescriptionBox", False))
    except Exception:
        panels = []

    def score(panel: object) -> int:
        points = 0
        try:
            owner = panel.OwnerMissionLog
            if owner is not None:
                if str(owner) != str(menu):
                    return -100
                points += 4
        except Exception:
            pass
        if _is_visible(panel):
            points += 2
        try:
            if panel.DescriptionScrollingBoxClip is not None:
                points += 1
        except Exception:
            pass
        return points

    scored = [(score(panel), panel) for panel in panels]
    for points, panel in sorted(scored, key=lambda item: item[0], reverse=True):
        if points < 0:
            continue
        add(panel)
    return result


def _dump_fields(obj: object, label: str) -> None:
    """Write the relevant live field names and values to the mod log."""
    if obj is None:
        log(f"<ap_probe> {label}: None")
        return
    try:
        log(f"<ap_probe> {label}: {obj} class={obj.Class}")
    except Exception:
        log(f"<ap_probe> {label}: {obj}")
    keys = (
        "mission",
        "description",
        "info",
        "panel",
        "list",
        "nav",
        "button",
        "text",
        "clip",
        "content",
        "owner",
    )
    try:
        names = dir(obj)
    except Exception as e:
        log(f"<ap_probe> {label}: dir failed: {e!r}")
        return
    for name in names:
        low = name.lower()
        if name.startswith("__") or not any(key in low for key in keys):
            continue
        try:
            value = getattr(obj, name)
        except Exception as e:
            log(f"<ap_probe>   {name} = <{e!r}>")
            continue
        if callable(value):
            continue
        try:
            text = repr(value)
        except Exception:
            text = "<no repr>"
        log(f"<ap_probe>   {name} = {text[:300]}")


def _dump_methods(obj: object, label: str) -> None:
    """Log callable names that may rebuild the mission list."""
    keys = ("mission", "list", "update", "refresh", "populate", "fill", "build", "item")
    try:
        names = dir(obj)
    except Exception:
        return
    found = []
    for name in names:
        low = name.lower()
        if name.startswith("__") or not any(key in low for key in keys):
            continue
        try:
            value = getattr(obj, name)
        except Exception:
            continue
        if callable(value):
            found.append(name)
    if found:
        log(f"<ap_probe> {label} methods: {', '.join(found[:40])}")


def _dump_text_field(field: object, label: str) -> None:
    if field is None:
        log(f"<ap_probe> {label}: None")
        return
    for member in ("text", "htmlText"):
        try:
            value = field.GetMemberValue(member)
        except Exception as e:
            log(f"<ap_probe> {label}.{member}: {e!r}")
            continue
        log(
            f"<ap_probe> {label}.{member} = "
            f"{getattr(value, 'AsString', '')!r} type={getattr(value, 'ASType', '?')!r}"
        )


def _dump_page_once(menu: object, desc: object) -> None:
    global _fields_dumped
    if _fields_dumped:
        return
    _fields_dumped = True
    log("<ap_page> page fields for diagnosis")
    _dump_fields(menu, "menu")
    _dump_methods(menu, "menu")
    _dump_fields(desc, "description")
    for panel in _description_candidates(menu)[:4]:
        _dump_fields(panel, "panel")
    cells = _list_cells(menu)
    log(f"<ap_probe> mission list cells: {len(cells)}")
    for index, cell in enumerate(cells[:3]):
        _dump_fields(cell, f"cell {index}")
        for name in _CELL_TEXT_FIELDS:
            field = _field(cell, name)
            if field is None:
                continue
            try:
                value = field.GetMemberValue("text")
            except Exception:
                continue
            log(f"<ap_probe>   cell {index} {name} = {getattr(value, 'AsString', '')!r}")
    _, field = _body_field(menu)
    _dump_text_field(field, "body")
    _dump_text_field(_field(menu, "CategoryTextField"), "category")


@command(description="Log the live AP page fields for diagnosis")
def ap_page_probe(args: argparse.Namespace) -> None:  # noqa: ARG001 - command signature
    try:
        menus = [
            menu
            for menu in unrealsdk.find_all("GFxMissionLogMenu", False)
            if "Default__" not in str(menu)
        ]
    except Exception as e:
        log(f"<ap_probe> menu search failed: {e!r}")
        return
    if not menus:
        log("<ap_probe> no mission page found")
        return
    for menu in menus[:2]:
        _dump_fields(menu, "menu")
        _dump_methods(menu, "menu")
        box = _field(menu, "MissionListBox")
        if box is not None:
            _dump_methods(box, "list")
        for panel in _description_candidates(menu)[:4]:
            _dump_fields(panel, "panel")
        cells = _list_cells(menu)
        log(f"<ap_probe> mission list cells: {len(cells)}")
        for index, cell in enumerate(cells[:3]):
            _dump_fields(cell, f"cell {index}")
        panel, box = _log_panel(menu)
        _dump_fields(box, "log text box")
        if box is not None:
            for path, child in _text_children(box):
                _dump_text_field(child, f"log text box.{path}")
        if panel is not None:
            _dump_text_field(_field(panel, "InfoPanelLabelClip"), "log title")
        _dump_text_field(_field(menu, "CategoryTextField"), "category")


def _field(obj: object, name: str) -> object | None:
    try:
        return getattr(obj, name)
    except Exception:
        return None


_CELL_TEXT_FIELDS = ("MissionName", "Label")


def _list_cells(menu: object) -> list[object]:
    """The live mission list cells, in list order."""
    box = _field(menu, "MissionListBox")
    if box is None:
        return []
    cells: list[object] = []
    try:
        infos = list(box.AllCells)
    except Exception:
        infos = []
    for info in infos:
        cell = _field(info, "Cell")
        if cell is None:
            continue
        try:
            if "Default__" in str(cell):
                continue
        except Exception:
            pass
        cells.append(cell)
    if cells:
        indices: list[int] = []
        for cell in cells:
            try:
                indices.append(int(cell.ListIndex))
            except Exception:
                indices.append(-1)
        if all(index >= 0 for index in indices):
            cells = [cell for _, cell in sorted(zip(indices, cells), key=lambda item: item[0])]
        return cells

    # Older menu builds keep cells only in the object list.
    try:
        live = list(unrealsdk.find_all("GFxMissionLogMenuItemCell", False))
    except Exception:
        return []
    for cell in live:
        try:
            if str(_field(cell, "OwningList")) != str(box):
                continue
            if "Default__" in str(cell):
                continue
        except Exception:
            continue
        cells.append(cell)
    return cells


def _cell_label_text(cell: object) -> str:
    label = _field(cell, "Label")
    if label is None:
        return ""
    for member in ("text", "htmlText"):
        try:
            text = str(getattr(label.GetMemberValue(member), "AsString", "") or "")
        except Exception:
            continue
        if text:
            return text
    return ""


def _write_cell(cell: object, text: str, index: int) -> str | None:
    """Set one row label. Return the old label text, or None on failure."""
    label = _field(cell, "Label")
    if label is None:
        _page_log(f"cell {index} label missing")
        return None
    old = _cell_label_text(cell)
    if not _set_field_text(label, text):
        if old:
            _set_field_text(label, old)
        _page_log(f"cell {index} label not set")
        return None
    return old


def _show_cell(cell: object) -> None:
    label = _field(cell, "Label")
    if label is not None:
        try:
            label.SetVisible(True)
        except Exception:
            pass
    for name in ("ProgressTextClip", "FriendsOnMissionTextField", "HintClip", "ActiveMissionIconClip"):
        _set_visible(cell, name, False)


def _restore_cell(cell: object, old: str) -> None:
    label = _field(cell, "Label")
    if label is not None:
        _set_field_text(label, old)
    try:
        cell.SetVisible(True)
    except Exception:
        pass


def _list_page_lines() -> list[str]:
    """The AP list, locked maps first, for a short list page."""
    open_areas, locked_areas = area_locks.area_status()
    lines = [
        f"ARCHIPELAGO {len(open_areas)} OPEN / {len(locked_areas)} LOCKED",
        f"LOCKED MAPS ({len(locked_areas)}):",
    ]
    lines.extend(f"- {name}" for name in locked_areas or ["none"])
    lines.append(f"OPEN MAPS ({len(open_areas)}):")
    lines.extend(f"- {name}" for name in open_areas or ["none"])
    lines.extend(["", *locks.gun_status_lines()])
    return lines


_TEXT_SETTERS = ("SetText", "SetHTMLText", "SetHtmlText", "SetDescriptionText", "SetLabelText")
_TEXT_CHILD_HINTS = ("text", "label", "description")
_text_target_logged: set[str] = set()


def _class_name(obj: object) -> str:
    try:
        return str(obj.Class.Name)
    except Exception:
        return ""


def _is_text_field(obj: object) -> bool:
    return "textfield" in _class_name(obj).lower()


def _object_children(obj: object) -> list[tuple[str, object]]:
    """The UObject-valued properties of obj, by name.

    In MissionLogMenu.swf the ECHO log panel's scrolling box is a container:
    logDescriptionBox.scrollingDescriptionText holds the real text field. The
    C++ side keeps that text field as a property of the container's wrapper.
    """
    names: list[str] = []
    try:
        names = [str(prop.Name) for prop in obj.Class._properties()]
    except Exception:
        try:
            names = [name for name in dir(obj) if not name.startswith("_")]
        except Exception:
            names = []
    result: list[tuple[str, object]] = []
    for name in names:
        try:
            value = getattr(obj, name)
        except Exception:
            continue
        if value is None or callable(value) or not hasattr(value, "Class"):
            continue
        try:
            if "Default__" in str(value):
                continue
        except Exception:
            continue
        result.append((name, value))
    return result


def _text_children(obj: object) -> list[tuple[str, object]]:
    """Text fields reachable from obj, nearest first, text-like names first."""
    found: list[tuple[str, object]] = []
    seen: set[str] = set()
    queue: list[tuple[str, object, int]] = [("", obj, 0)]
    while queue:
        path, node, depth = queue.pop(0)
        children = _object_children(node)
        children.sort(key=lambda item: not any(h in item[0].lower() for h in _TEXT_CHILD_HINTS))
        for name, child in children:
            key = str(child)
            if key in seen:
                continue
            seen.add(key)
            child_path = f"{path}.{name}" if path else name
            if _is_text_field(child):
                found.append((child_path, child))
            elif depth < 2 and "gfx" in _class_name(child).lower():
                queue.append((child_path, child, depth + 1))
    return found


def _call_setter(obj: object, text: str) -> str:
    """Call a native text setter on obj. Return its name, or "" if none worked."""
    for name in _TEXT_SETTERS:
        try:
            func = getattr(obj, name)
        except Exception:
            continue
        if not callable(func):
            continue
        for args in ((text,), (text, True), (text, False)):
            try:
                func(*args)
                return name
            except TypeError:
                continue
            except Exception:
                break
    return ""


def _write_text(target: object, text: str, label: str) -> bool:
    """Write text to a panel, its wrapper or the text fields inside it.

    Every route must read the text back from a real text field. The old code
    accepted a write that did not throw, which is why it reported success
    while nothing changed on screen.
    """
    probe = text.splitlines()[0][:20] if text else ""

    def readback(fields: list[tuple[str, object]]) -> str:
        for path, field in fields:
            got, _, _ = _read_field_text(field)
            if probe and probe in got:
                return path
        return ""

    fields = [("", target)] if _is_text_field(target) else _text_children(target)
    if label not in _text_target_logged:
        _text_target_logged.add(label)
        log(
            f"<ap_page> {label}: {_class_name(target)}, text fields: "
            + (", ".join(f"{p or 'self'}={_class_name(f)}" for p, f in fields) or "none")
        )

    setter = _call_setter(target, text)
    if setter:
        path = readback(fields)
        if path:
            _page_log(f"{label}: set with {setter}() (read back from {path or 'self'})")
            return True
    for path, field in fields:
        setter = _call_setter(field, text)
        if setter and readback([(path, field)]):
            _page_log(f"{label}: set with {path or 'self'}.{setter}()")
            return True
        if _set_field_text(field, text):
            _page_log(f"{label}: set through {path or 'self'} member")
            return True
    _page_log(f"{label}: no text field took the text")
    return False


def _log_panel(menu: object) -> tuple[object | None, object | None]:
    """The ECHO log panel and its scrolling text box.

    MissionLogMenu.swf: only logDescriptionBox has scrollingDescriptionText.
    missionDescriptionBox has an objective list and no body text at all.
    """
    panel = _field(menu, "LogDescriptionBoxClip")
    if panel is None:
        for candidate in _description_candidates(menu):
            if _field(candidate, "DescriptionScrollingBoxClip") is not None:
                panel = candidate
                break
    if panel is None:
        return None, None
    return panel, _field(panel, "DescriptionScrollingBoxClip")


def _body_field(menu: object) -> tuple[object | None, object | None]:
    """Kept for the probe commands."""
    return _log_panel(menu)


def _apply_body_page(menu: object, force: bool = False) -> bool:
    """Show the ECHO log panel with the AP list in its scrolling text box."""
    global _page_applied, _page_fail_count
    panel, box = _log_panel(menu)
    if panel is None:
        _page_log("no ECHO log panel on this page")
        return False
    if box is None:
        _page_log("ECHO log panel has no scrolling text box yet")
        return False
    try:
        lines = _list_page_lines()
    except Exception as e:
        _page_log(f"AP list build failed ({e!r})")
        return False
    # The title goes in the panel's own header label.
    body = lines[1:] if len(lines) > 1 else lines
    if not _write_text(box, "\n".join(body), "log text box"):
        return False

    for widget in (panel, box):
        try:
            widget.SetVisible(True)
        except Exception:
            pass
    title = _field(panel, "InfoPanelLabelClip")
    if title is None or not _set_field_text(title, lines[0]):
        _set_visible(panel, "InfoPanelLabelClip", False)
    else:
        _set_visible(panel, "InfoPanelLabelClip", True)
    for name in (
        "ActiveMissionIconClip",
        "InfoPanelSecondaryLabelClip",
        "MissionTimerClip",
        "ObjectiveList",
        "ReplayAudioHint",
    ):
        _set_visible(panel, name, False)

    _set_visible(menu, "MissionDescriptionBoxClip", False)
    for name in (
        "MissionListBox",
        "AudioLogClip",
        "CategoryTextField",
        "FilterHintClip",
        "FilterTextClip",
        "EmptyTextField",
        "NavBarList",
        "NavBarHint",
        "NavBarHintPrev",
        "NavBarHintNext",
    ):
        _set_visible(menu, name, False)
    if not _is_visible(panel):
        _page_log("ECHO log panel stayed hidden")
        return False
    _page_fail_count = 0
    if not _page_applied or force:
        _page_applied = True
        log(f"<ap_page> AP list now fills the Log tab ({len(lines)} lines)")
    return True


def _apply_list_page(menu: object, force: bool = False) -> bool:
    """Fill the mission list cells when no description text field exists."""
    global _page_applied, _page_fail_count
    cells = _list_cells(menu)
    if not cells:
        _page_log("mission list cells missing")
        return False
    if len(cells) < 2:
        _page_log("mission list has fewer than 2 rows")
        return False
    try:
        lines = _list_page_lines()
    except Exception as e:
        _page_log(f"AP list build failed ({e!r})")
        return False
    if len(lines) > len(cells):
        hidden = len(lines) - len(cells) + 1
        keep = len(cells) - 1
        if keep >= 2:
            lines = lines[:keep] + [f"+{hidden} more - run ap_status"]
        else:
            # A one or two row list still shows the title and the counts.
            lines = lines[:len(cells)]

    attempt = min(len(lines), len(cells))
    done: list[tuple[object, str]] = []
    for index in range(attempt):
        cell = cells[index]
        old = _write_cell(cell, lines[index], index)
        if old is None:
            for done_cell, old_text in done:
                _restore_cell(done_cell, old_text)
            _page_log("AP text not set - mission page left as is")
            return False
        done.append((cell, old))
    written = len(done)
    for cell, _ in done:
        _show_cell(cell)
    for cell in cells[attempt:]:
        try:
            cell.SetVisible(False)
        except Exception:
            pass

    for name in (
        "MissionDescriptionBoxClip",
        "LogDescriptionBoxClip",
        "AudioLogClip",
        "FilterHintClip",
        "FilterTextClip",
        "EmptyTextField",
        "CategoryTextField",
        "NavBarList",
        "NavBarHint",
        "NavBarHintPrev",
        "NavBarHintNext",
    ):
        _set_visible(menu, name, False)
    _page_fail_count = 0
    if not _page_applied or force:
        _page_applied = True
        log(f"<ap_page> AP list now fills the mission list ({written} lines)")
    return True


def _restore_missions(menu: object) -> None:
    """Put the game's mission names back when the AP page cannot show."""
    cells = _list_cells(menu)
    if not cells:
        return
    try:
        items = list(menu.MissionBoxItems)
    except Exception:
        return
    restored = 0
    for index, cell in enumerate(cells):
        if index >= len(items):
            break
        label = _field(cell, "Label")
        if label is None or _cell_label_text(cell):
            continue
        item = items[index]
        try:
            if not bool(item.bValid):
                continue
            text = str(item.DisplayText)
        except Exception:
            continue
        if not text or text.startswith("<") or text == "None":
            continue
        if _set_field_text(label, text):
            restored += 1
    if restored:
        _page_log(f"restored {restored} mission rows")


def _apply_ap_page(force: bool = False, menu: object | None = None) -> bool:
    """Replace the mission list and details with the AP list on the live page."""
    global _applying
    if _applying:
        return False
    _applying = True
    try:
        return _apply_ap_page_locked(force, menu)
    finally:
        _applying = False


def _apply_ap_page_locked(force: bool = False, menu: object | None = None) -> bool:
    global _page_applied, _page_fail_count
    if menu is None:
        try:
            menus = [
                candidate
                for candidate in unrealsdk.find_all("GFxMissionLogMenu", False)
                if "Default__" not in str(candidate)
            ]
        except Exception as e:
            _page_log(f"menu search failed ({e!r})")
            return False
        if not menus:
            _page_log("mission page not found yet")
            return False
        menu = next((candidate for candidate in menus if _is_visible(candidate)), None)
        if menu is None:
            if not _status_menu_visible():
                return False
            menu = menus[-1]
    else:
        try:
            if "Default__" in str(menu):
                return False
        except Exception:
            return False
        if not _is_visible(menu) and not _status_menu_visible():
            return False

    if _apply_body_page(menu, force):
        return True
    if _apply_list_page(menu, force):
        return True
    _restore_missions(menu)
    _page_fail_count += 1
    if _list_cells(menu):
        _dump_page_once(menu, None)
    _page_log("mission page left as is")
    return False


def _request_tick_apply(ticks: int = 600, reset: bool = False) -> None:
    """Keep trying to apply the page after the menu transition starts."""
    global _tick_apply_left, _tick_count, _page_applied
    if reset:
        _page_applied = False
        _tick_count = 0
    _tick_apply_left = max(_tick_apply_left, ticks)


def _stop_tick_apply() -> None:
    global _tick_apply_left
    _tick_apply_left = 0


def _tick_page(obj: object) -> None:
    """Retry on the live mission page tick, when its fields are ready."""
    global _tick_apply_left, _tick_count
    if not IS_BL3:
        return
    try:
        name = str(obj.Class).lower()
    except Exception:
        return
    if "statusmenu" in name:
        # The status menu always ticks while the pause menu is open. Use it
        # when the mission page's own tick is not called.
        if "missionlog" not in _submenu_name(obj):
            return
        try:
            menus = [
                menu
                for menu in unrealsdk.find_all("GFxMissionLogMenu", False)
                if "Default__" not in str(menu)
            ]
        except Exception:
            menus = []
        menu = next((candidate for candidate in menus if _is_visible(candidate)), None)
        if menu is not None:
            _tick_page(menu)
        return
    if "missionlog" not in name:
        return
    if not _is_visible(obj):
        _tick_apply_left = 0
        return
    _tick_count += 1
    _page_log("tick on the mission page")
    if _page_applied:
        # Keep the page correct while the player leaves it open. One apply a
        # second is enough; the first tick of a new open applies at once.
        if _tick_count > 1 and _tick_count % 60 != 0:
            return
    else:
        if _tick_apply_left <= 0:
            return
        _tick_apply_left -= 1
    _apply_ap_page(menu=obj)
    if _tick_count % 60 == 0:
        _rename_pause_tabs()


def _is_log_info(info: object) -> bool:
    # Check each field alone. Joining them turns Log + Icon_Log into
    # "logiconlog", which does not match any accepted value.
    for field in ("MenuID", "IconFrameName"):
        try:
            value = str(getattr(info, field, "") or "")
        except Exception:
            continue
        compact = value.lower().replace(" ", "").replace("_", "").replace("-", "")
        if "mission" in compact or compact in ("log", "iconlog"):
            return True
    return False


def _log_button_index(nav: object) -> int | None:
    try:
        buttons = nav.NavigationButtons
        count = len(buttons)
    except Exception:
        return None
    if count == 0:
        return None
    for index in range(count):
        if _is_log_info(getattr(buttons[index], "ButtonInfo", None)):
            return index
    # The pause menu tab order always starts with Log.
    return 0


def _rename_button(button: object) -> bool:
    """Set one nav button label to AP and prove it with a readback."""
    global _rename_error_logged
    last_error: Exception | None = None
    try:
        button.SetLabelText("AP", True)
    except Exception as e:
        last_error = e
    # Set the label clip too. Some builds draw the tab text from this clip.
    label = _field(button, "Label")
    if label is not None:
        _set_field_text(label, "AP")
    text = ""
    if label is not None:
        try:
            text = str(getattr(label.GetMemberValue("text"), "AsString", "") or "")
        except Exception:
            pass
    if text == "AP":
        return True
    if not _rename_error_logged:
        _rename_error_logged = True
        log(f"<ap_tab> tab label did not read back AP: {last_error!r}, label={text!r}")
    return False


def _rename_bar(nav: object) -> bool:
    """Rename the Log button on one nav bar. True if it now says AP."""
    global _nav_ids_logged
    try:
        buttons = nav.NavigationButtons
    except Exception:
        return False
    if not _nav_ids_logged:
        try:
            ids = [
                f"{getattr(button.ButtonInfo, 'MenuID', '?')}/"
                f"{getattr(button.ButtonInfo, 'IconFrameName', '?')}"
                for button in buttons
            ]
        except Exception:
            pass
        else:
            _nav_ids_logged = True
            log(f"<ap_tab> pause tabs: {', '.join(ids)}")
    index = _log_button_index(nav)
    if index is None:
        return False
    return _rename_button(buttons[index])


def _live_nav_bars() -> list[object]:
    """Find the live nav bar, even when the status menu field is not ready."""
    bars: list[object] = []
    seen: set[str] = set()

    def add(bar: object) -> None:
        if bar is None:
            return
        try:
            key = str(bar)
        except Exception:
            return
        if key == "None" or "Default__" in key or key in seen:
            return
        seen.add(key)
        bars.append(bar)

    try:
        for bar in unrealsdk.find_all("GFxStatusMenuNavBar", False):
            add(bar)
    except Exception:
        pass

    try:
        for menu in unrealsdk.find_all("GFxStatusMenu", False):
            if "Default__" in str(menu):
                continue
            try:
                add(menu.StatusMenuNavBar)
            except Exception:
                continue
    except Exception:
        pass
    return bars


def _rename_pause_tabs() -> None:
    """Rename the Log tab. Direct buttons work when the bar has no list."""
    global _rename_done
    try:
        buttons = [
            button
            for button in unrealsdk.find_all("GFxStatusMenuNavBarButton", False)
            if "Default__" not in str(button)
        ]
    except Exception:
        buttons = []
    found = False
    for button in buttons:
        if not _is_log_info(getattr(button, "ButtonInfo", None)):
            continue
        found = True
        if _rename_button(button):
            if not _rename_done:
                _rename_done = True
                log("<ap_tab> renamed the Log tab to AP")
            return
    for bar in _live_nav_bars():
        if _rename_bar(bar):
            if not _rename_done:
                _rename_done = True
                log("<ap_tab> renamed the Log tab to AP")
            return
    _page_log("Log tab found but its label could not be set" if found else "Log tab button not ready")


def _log_hook(name: str, detail: str = "") -> None:
    if name in _hook_seen:
        return
    _hook_seen.add(name)
    log(f"<ap_tab> hook {name}{detail}")


def _submenu_name(status_menu: object) -> str:
    """Return the current submenu id, or its class name."""
    try:
        raw = str(status_menu.CurrentSubmenuId)
    except Exception:
        raw = ""
    compact = raw.lower().replace("_", "").replace(" ", "")
    if compact and compact not in ("none", "null", "''"):
        return compact
    try:
        submenu = status_menu.CurrentSubmenu
        if submenu is not None:
            return str(submenu.Class).lower()
    except Exception:
        pass
    return ""


if IS_BL3:
    @hook("/Script/OakGame.GFxStatusMenuNavBar:OnNavButtonClicked", Type.POST)
    def _on_nav_clicked(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        global _shown_for_log
        # Confirm the hook field name on the first run: the SDK calls it BUTTON.
        button = getattr(args, "BUTTON", None)
        if button is None:
            button = getattr(args, "Button", None)
        info = getattr(button, "ButtonInfo", None)
        _log_hook("nav")
        if info is not None and _is_log_info(info):
            _rename_pause_tabs()
            # The page may not exist yet. Do not open a dialog here: the
            # tick retry and submenu-ready hooks own the fallback.
            _request_tick_apply(reset=True)
            _shown_for_log = bool(_apply_ap_page())
        else:
            _stop_tick_apply()
            _shown_for_log = False

    @hook("/Script/OakGame.GFxStatusMenu:OnPlayTransitionAnimation", Type.POST)
    def _on_status_transition(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        global _shown_for_log
        name = _submenu_name(obj)
        _log_hook("transition", f": {name or '?'}")
        _rename_pause_tabs()
        if "missionlog" in name or name == "log":
            # The page fields are usually empty during the intro. The update
            # hook retries when the game has built the widgets.
            _request_tick_apply(reset=True)
            _shown_for_log = bool(_apply_ap_page())
            if not _shown_for_log:
                _page_log(f"transition to {name} without an AP page")
        else:
            _stop_tick_apply()
            _shown_for_log = False

    @hook("/Script/OakGame.GFxStatusMenuSubmenu:OnIntoAnimationComplete", Type.POST)
    def _on_submenu_ready(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        global _shown_for_log
        try:
            class_name = str(obj.Class).lower()
        except Exception:
            return
        _log_hook("submenu", f": {class_name}")
        _rename_pause_tabs()
        if "missionlog" in class_name:
            _request_tick_apply(reset=True)
            _shown_for_log = bool(_apply_ap_page(menu=obj))
            if not _shown_for_log:
                # Do not cover the page with a dialog. ap_status is there if
                # the live build cannot take the text.
                _page_log("no AP page after the intro - use ap_status")
        else:
            _stop_tick_apply()
            _shown_for_log = False

    @hook("/Script/OakGame.GFxMissionLogMenu:SetLookingAtMissionInfo", Type.POST)
    def _on_mission_info(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        # The game fills the detail panel when the page opens. Use its own
        # update as a reliable point to put the AP text back.
        global _shown_for_log
        _log_hook("mission_info")
        if _is_visible(obj) or _status_menu_visible():
            _rename_pause_tabs()
            # Replace the mission text the game just wrote. Do not open a
            # dialog here: the page should win, and a dialog would cover it.
            _shown_for_log = bool(_apply_ap_page(menu=obj))
            if _shown_for_log:
                _request_tick_apply(120)

    def _on_mission_update(obj: UObject) -> None:
        """Use the page's own update events after it has built its widgets."""
        global _shown_for_log
        _log_hook("mission_update")
        if not _is_visible(obj) and not _status_menu_visible():
            return
        _rename_pause_tabs()
        if _apply_ap_page(menu=obj):
            _shown_for_log = True
            _request_tick_apply(120)

    @hook("/Script/OakGame.GFxMissionLogMenu:UpdatePauseHint", Type.POST)
    def _on_pause_hint(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _on_mission_update(obj)

    @hook("/Script/OakGame.GFxMissionLogMenu:OnMissionSelectionChanged", Type.POST)
    def _on_mission_selection(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _on_mission_update(obj)

    @hook("/Script/OakGame.GFxMissionLogMenu:OnNavCellSelectionChanged", Type.POST)
    def _on_nav_selection(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _on_mission_update(obj)

    @hook("/Script/ScaleformUI.GFxMoviePlayer:OnTick", Type.POST)
    def _on_movie_tick(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _tick_page(obj)

    @hook("/Script/OakGame.GFxMissionLogMenu:OnTick", Type.POST)
    def _on_missionlog_tick(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _tick_page(obj)

    @hook("/Script/ScaleformUI.GFxMoviePlayer:OnGameTick", Type.POST)
    def _on_movie_game_tick(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _tick_page(obj)

    @hook("/Script/OakGame.GFxMissionLogMenu:OnGameTick", Type.POST)
    def _on_missionlog_game_tick(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> None:
        _tick_page(obj)


# ---------------------------------------------------------------------------
# Esc pause menu entry
#
# The Log-tab rewrite above cannot work on the live game: in MissionLogMenu.swf
# only logDescriptionBox (the ECHO log panel) has a scrolling text field. The
# mission panel (missionDescriptionBox) has an objective list only, which is why
# MissionDescriptionBoxClip.DescriptionScrollingBoxClip is None. The game also
# rebuilds those widgets, so any text pushed into them is lost again.
#
# This adds an "ARCHIPELAGO" button to the Esc menu instead, the same way the
# SDK's bl3_mod_menu adds "MODS", and opens the AP list in a dialog box.
#
# bl3_mod_menu owns the one AddMenuItem callback slot. Replacing it would drop
# the MODS button, so we find its callback and call it from ours.
# ---------------------------------------------------------------------------

# bl3_mod_menu already borrows this callback for its buttons. Its click hook
# ignores buttons that are not its own while the outermost menu is shown.
_AP_BUTTON_CALLBACK = "OnInviteListClearClicked"
_AP_BUTTON_TEXT = "ARCHIPELAGO"
# bl3_mod_menu's MENU_STATE_OUTERMOST_MAIN_MENU: the normal Esc / title menu.
_MENU_STATE_OUTERMOST = 0

_ap_button_idx = -1
_mod_menu_add_item_cb: Any = None
_pause_entry_installed = False

try:
    from bl3_mod_menu.native.outer_menu import (
        add_menu_item as _native_add_menu_item,
        get_menu_state as _native_get_menu_state,
        set_add_menu_item_callback as _native_set_add_menu_item_callback,
    )
except Exception as _e:
    _native_add_menu_item = None
    _native_get_menu_state = None
    _native_set_add_menu_item_callback = None
    log(f"<ap_menu> bl3_mod_menu native menu not available: {_e!r}")


def _find_mod_menu_callback() -> Any:
    """Find bl3_mod_menu's AddMenuItem callback.

    It is registered with @set_add_menu_item_callback, which returns None, so
    the module name add_menu_item_hook is None. The function itself is still
    alive (the native module holds it), so look it up through the gc.
    """
    import gc
    import types

    for obj in gc.get_objects():
        if (
            isinstance(obj, types.FunctionType)
            and obj.__name__ == "add_menu_item_hook"
            and obj.__module__ == "bl3_mod_menu.outer_menu"
        ):
            return obj
    return None


def _ap_add_menu_item(
    menu: UObject,
    text: str,
    callback_name: str,
    big: bool,
    always_minus_one: int,
) -> int:
    """Put ARCHIPELAGO just above MODS / Quit, then let bl3_mod_menu run."""
    global _ap_button_idx
    if callback_name == "OnQuitClicked":
        try:
            _ap_button_idx = _native_add_menu_item(  # type: ignore[misc]
                menu, _AP_BUTTON_TEXT, _AP_BUTTON_CALLBACK, False, -1
            )
        except Exception as e:
            _ap_button_idx = -1
            log(f"<ap_menu> could not add the {_AP_BUTTON_TEXT} button: {e!r}")
    return _mod_menu_add_item_cb(menu, text, callback_name, big, always_minus_one)


def _install_pause_entry() -> None:
    global _mod_menu_add_item_cb, _pause_entry_installed
    if _pause_entry_installed or _native_set_add_menu_item_callback is None:
        return
    # Make sure bl3_mod_menu has registered its own callback first.
    try:
        import bl3_mod_menu.outer_menu  # noqa: F401
    except Exception as e:
        log(f"<ap_menu> bl3_mod_menu not loaded, no pause menu button: {e!r}")
        return
    previous = _find_mod_menu_callback()
    if previous is None:
        # Without it, replacing the slot would remove the MODS button.
        log("<ap_menu> bl3_mod_menu callback not found, no pause menu button")
        return
    _mod_menu_add_item_cb = previous
    _native_set_add_menu_item_callback(_ap_add_menu_item)
    _pause_entry_installed = True
    log(f"<ap_menu> {_AP_BUTTON_TEXT} button added to the pause menu")


# The AP list lives on the Log tab. Set this to True to also get an
# ARCHIPELAGO button in the Esc menu (then import _on_pause_entry_clicked in
# __init__.py so its click hook is enabled).
PAUSE_MENU_BUTTON = False

if IS_BL3:
    if PAUSE_MENU_BUTTON:
        _install_pause_entry()

    @hook(f"/Script/OakGame.GFxMainAndPauseBaseMenu:{_AP_BUTTON_CALLBACK}", Type.PRE)
    def _on_pause_entry_clicked(
        obj: UObject,
        args: WrappedStruct,
        ret: Any,
        func: BoundFunction,
    ) -> type[Block] | None:
        if _ap_button_idx < 0 or _native_get_menu_state is None:
            return None
        try:
            # The mods list reuses the same callback and indices.
            if _native_get_menu_state(obj) != _MENU_STATE_OUTERMOST:
                return None
            pressed = args.PressedButton
            pressed_idx = next(
                (idx for idx, entry in enumerate(obj.MenuItems) if entry.MenuItem == pressed),
                -1,
            )
        except Exception as e:
            log(f"<ap_menu> click check failed: {e!r}")
            return None
        if pressed_idx != _ap_button_idx:
            return None
        try:
            show_status()
        except Exception as e:
            log(f"<ap_menu> could not show the AP list: {e!r}")
        return Block
