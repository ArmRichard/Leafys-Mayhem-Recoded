from __future__ import annotations

import argparse
import json
from pathlib import Path

from mods_base import command, get_pc

from .utils import get_location_id, log, send_location_check

# No challenge-completion hook has been verified for Wonderlands (neither real
# mod repo I searched touches challenges), so instead of guessing a hook path
# - an unknown path throws at registration and stops the whole mod loading -
# these two commands find the completion state from the live game:
#   1. ap_challenge_snapshot  - before collecting a golden die
#   2. collect a golden die
#   3. ap_challenge_diff      - logs every challenge-related value that changed
# The changed keys show which field flips on completion, which is what a
# polling tracker (like the mission one in hooks.py) would watch.
# Property/object names that count as challenge state. The save schema (from the
# TTW save editor) keeps collected dice under "tracked interactions", so those
# are matched as well as anything named "challenge".
_KEYWORDS = ("challenge", "trackedinteraction", "tracked_interaction", "goldendice")
_MAX_DEPTH = 4
_MAX_NODES = 6000
_MAX_ARRAY = 400

_snapshot: dict[str, str] | None = None


def _matches(text: str) -> bool:
    low = text.lower()
    return any(k in low for k in _KEYWORDS)


def _is_object(value) -> bool:
    return hasattr(value, "Class") and hasattr(value, "_get_field")


def _flatten_value(value, key: str, out: dict[str, str], seen: set[str], depth: int, budget: list[int]) -> None:
    if budget[0] <= 0:
        return
    budget[0] -= 1

    if value is None or isinstance(value, (bool, int, float, str)):
        out[key] = repr(value)
        return

    if _is_object(value):
        text = str(value)
        out[key] = text[:160]
        if depth < _MAX_DEPTH and _matches(text) and text not in seen:
            seen.add(text)
            _flatten_object(value, key, out, seen, depth + 1, budget)
        return

    try:
        items = list(value)
    except Exception:
        # Structs (e.g. TrackedInteractions[n]) must not be truncated: the
        # interesting field (CompletedInstances) sits past 160 characters.
        out[key] = str(value)
        return

    out[f"{key}.<len>"] = str(len(items))
    for i, item in enumerate(items[:_MAX_ARRAY]):
        _flatten_value(item, f"{key}[{i}]", out, seen, depth, budget)


def _flatten_object(obj, path: str, out: dict[str, str], seen: set[str], depth: int, budget: list[int]) -> None:
    try:
        props = list(obj.Class._properties())
    except Exception:
        return
    for prop in props:
        if budget[0] <= 0:
            return
        try:
            name = prop.Name
            value = obj._get_field(prop)
        except Exception:
            continue
        _flatten_value(value, f"{path}.{name}", out, seen, depth, budget)


def _collect() -> dict[str, str]:
    out: dict[str, str] = {}
    seen: set[str] = set()
    budget = [_MAX_NODES]

    pc = get_pc()
    roots = [("pc", pc)]
    for attr in ("PlayerState", "Pawn"):
        try:
            roots.append((f"pc.{attr}", getattr(pc, attr)))
        except Exception:
            pass

    for label, root in roots:
        if root is None:
            continue
        try:
            props = list(root.Class._properties())
        except Exception as e:
            log(f"<challenge> couldn't list properties of {label}: {e!r}")
            continue
        names = [p.Name for p in props if _matches(p.Name)]
        log(f"<challenge> {label}: challenge-named properties = {names}")
        for prop in props:
            if not _matches(prop.Name):
                continue
            try:
                value = root._get_field(prop)
            except Exception as e:
                out[f"{label}.{prop.Name}"] = f"<unreadable: {e!r}>"
                continue
            _flatten_value(value, f"{label}.{prop.Name}", out, seen, 0, budget)

    if budget[0] <= 0:
        log(f"<challenge> hit the {_MAX_NODES}-value cap - some values were not read")
    return out


def _write(name: str, data) -> None:
    path = Path(__file__).parent / name
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        log(f"<challenge> wrote {path}")
    except Exception as e:
        log(f"<challenge> couldn't write {path}: {e!r}")


@command(description="Record every challenge-related value on the player, before collecting a golden die")
def ap_challenge_snapshot(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    global _snapshot
    try:
        _snapshot = _collect()
    except Exception as e:
        log(f"<challenge> snapshot failed: {e!r}")
        return
    log(f"<challenge> snapshot saved: {len(_snapshot)} values")
    _write("challenge_snapshot.json", _snapshot)


@command(description="Log which challenge-related values changed since ap_challenge_snapshot")
def ap_challenge_diff(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    if _snapshot is None:
        log("<challenge> run ap_challenge_snapshot first")
        return
    try:
        now = _collect()
    except Exception as e:
        log(f"<challenge> diff failed: {e!r}")
        return

    changed = {}
    for key in sorted(set(_snapshot) | set(now)):
        before, after = _snapshot.get(key), now.get(key)
        if before != after:
            changed[key] = {"before": before, "after": after}

    log(f"<challenge> {len(changed)} value(s) changed")
    for key, change in list(changed.items())[:60]:
        log(f"<challenge>   {key}: {change['before']} -> {change['after']}")
    if len(changed) > 60:
        log(f"<challenge>   ... {len(changed) - 60} more, see challenge_diff.json")
    _write("challenge_diff.json", changed)


@command(description="Log the full tracked-interaction (golden dice) state on the player")
def ap_dice_state(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    pc = get_pc()
    try:
        entries = list(pc.TrackedInteractions)
    except Exception as e:
        log(f"<dice> couldn't read pc.TrackedInteractions: {e!r}")
        return
    log(f"<dice> {len(entries)} tracked interaction entr(y/ies)")
    for i, entry in enumerate(entries):
        log(f"<dice> [{i}] {entry}")
        try:
            names = [p.Name for p in entry._properties()]
            log(f"<dice> [{i}] fields: {names}")
        except Exception as e:
            log(f"<dice> [{i}] couldn't list fields: {e!r}")
    try:
        log(f"<dice> luck handles: {len(list(pc.TrackedInteractionsAttributeModifierHandles))}")
    except Exception as e:
        log(f"<dice> couldn't read handles: {e!r}")


# ---- Lucky Dice tracker -------------------------------------------------------
# pc.TrackedInteractions holds one entry per tracked-interaction type; the
# GoldenDice entry's CompletedInstances is a list of FGuid structs {A,B,C,D}
# (signed int32 each). Formatted as 4 x %08X they equal the GUID in
# Challenge_TrackedInteraction_GoldenDice_<GUID> (verified against the dice
# data). The check name sent is "Lucky Dice: <GUID>".
_DICE_POLL_TICKS = 60
_dice_ticks = 0
_dice_done: set[str] = set()
_dice_reported: set[str] = set()
_dice_last_summary = ""


def _guid_hex(g) -> str:
    return "".join(f"{int(x) & 0xFFFFFFFF:08X}" for x in (g.A, g.B, g.C, g.D))


def _collected_dice() -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for entry in get_pc().TrackedInteractions:
        if "goldendice" not in str(entry.TrackedInteractionData).lower():
            continue
        for g in entry.CompletedInstances:
            guid = _guid_hex(g)
            if guid not in seen:
                seen.add(guid)
                out.append(guid)
    return out


def check_lucky_dice(force: bool = False) -> None:
    """Called from the player tick; polls a few times a second at most."""
    global _dice_ticks, _dice_last_summary
    _dice_ticks += 1
    if not force and _dice_ticks % _DICE_POLL_TICKS:
        return
    try:
        collected = _collected_dice()
    except Exception as e:
        msg = f"<dice> couldn't read collected dice: {e!r}"
        if msg != _dice_last_summary:  # log each distinct error once
            _dice_last_summary = msg
            log(msg)
        return

    # Report every new Lucky Dice id once so it can be matched to its row.
    # ap_dice_check (force) repeats the id of every collected dice.
    for guid in collected:
        if not force and guid in _dice_reported:
            continue
        _dice_reported.add(guid)
        ap_id = get_location_id(f"Lucky Dice: {guid}")
        if ap_id is None:
            log(f"<dice> Lucky Dice id: {guid} (no AP location id yet)")
            log(f"<dice> add 'Lucky Dice: {guid}' to locations_wonderlands.json")
        else:
            log(f"<dice> Lucky Dice id: {guid} (AP location id {ap_id})")

    pending = [g for g in collected if g not in _dice_done]
    known = [g for g in pending if get_location_id(f"Lucky Dice: {g}") is not None]
    summary = (f"<dice> {len(collected)} collected, {len(pending)} unsent, "
               f"{len(known)} of those in locations.json")
    if force or summary != _dice_last_summary:  # only log when it changes
        _dice_last_summary = summary
        log(summary)

    for guid in known:
        if send_location_check(f"Lucky Dice: {guid}"):
            _dice_done.add(guid)


@command(description="Force a Lucky Dice check now and log what it found")
def ap_dice_check(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    check_lucky_dice(force=True)


# ---- Challenge state cache ----------------------------------------------------
# pc.ChallengeProvider.ChallengesComponent.LocalChallengeDataCache is a list of
# {CCOwner, ChallengeState: {ChallengeClass, ...}} entries (750 in the earlier
# snapshot), probably the runtime state of every challenge - including the map
# ones (marbles, poetry pages, rune switches, shrine pieces, obelisks). The old
# snapshot cut each entry at 160 characters, hiding the completion fields.
_CACHE_KINDS = (
    "GoldenDice", "LostMarble", "PoetryPage", "RuneSwitch", "Obelisk",
    "ShrinePiece", "Shrine", "BottleCap", "TinaShortcut", "Chest",
)


def _cache_entries():
    return list(get_pc().ChallengeProvider.ChallengesComponent.LocalChallengeDataCache)


@command(description="Write every challenge's full state (LocalChallengeDataCache) to challenge_cache.json")
def ap_challenge_cache(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    try:
        entries = _cache_entries()
    except Exception as e:
        log(f"<cache> couldn't read LocalChallengeDataCache: {e!r}")
        return

    rows = [str(e) for e in entries]
    log(f"<cache> {len(rows)} entries")
    try:
        state = entries[0].ChallengeState
        log(f"<cache> ChallengeState fields: {[p.Name for p in state._properties()]}")
    except Exception as e:
        log(f"<cache> couldn't list ChallengeState fields: {e!r}")
    for i in range(min(3, len(rows))):
        log(f"<cache> [{i}] {rows[i][:700]}")

    tally = {k: sum(1 for r in rows if k.lower() in r.lower()) for k in _CACHE_KINDS}
    log(f"<cache> matches by kind: { {k: v for k, v in tally.items() if v} }")
    _write("challenge_cache.json", rows)
