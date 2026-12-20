from __future__ import annotations

import argparse
import re

import unrealsdk
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

from mods_base import command, hook

from .utils import log

ALL_TIERS = ("Common", "Uncommon", "Rare", "VeryRare", "Legendary")
TIER_ALIASES = {
    "common": "Common",
    "uncommon": "Uncommon",
    "rare": "Rare",
    "epic": "VeryRare",
    "veryrare": "VeryRare",
    "very rare": "VeryRare",
    "legendary": "Legendary",
}

MODE_NONE = 0
MODE_RARITY = 1
MODE_TYPE = 2
MODE_BOTH_SEPARATE = 3
MODE_BOTH_TOGETHER = 4

MODE_NAMES = {
    MODE_NONE: "off",
    MODE_RARITY: "rarity only",
    MODE_TYPE: "weapon type only",
    MODE_BOTH_SEPARATE: "rarity + weapon type",
    MODE_BOTH_TOGETHER: "rarity + weapon type together",
}

# AP unlock state. All of these are filled by slot data and item names only.
# No Unreal object is touched here; the game thread applies the result.
_gun_mode = MODE_NONE
_unlocked_types: set[str] = set()
_unlocked_rarities: set[str] = set()
_unlocked_combos: set[tuple[str, str]] = set()
_manual_locked_types: set[str] = set()
_gun_item_info: dict[int, dict] = {}
_item_names: dict[int, str] = {}
_pending_item_ids: list[int] = []
_apply_pending = False
_state_logged = False

# The rarity attribute hook is only for the manual ap_lock_rarity command.
# AP gun locks use the gun pools below, so other gear (shields, grenades,
# class mods) is not affected.
_manual_rarity_locks: set[str] = set()
_rarity_hook_enabled = False

_LOCAL_RARITY_RE = re.compile(r"Att_LocalRarityModifier_\d+_([A-Za-z]+)")
_seen_attributes: set[str] = set()

WEAPON_TYPE_FOLDERS = ("Pistols", "Shotguns", "SMGs", "SniperRifles", "AssaultRifles", "HeavyWeapons")

_GUNS_POOL_BASE = "/Game/GameData/Loot/ItemPools/Guns"
RARITY_POOLS: dict[str, str] = {
    tier: f"{_GUNS_POOL_BASE}/ItemPool_Guns_{tier}.ItemPool_Guns_{tier}" for tier in ALL_TIERS
}

WEAPON_TYPE_SUBPOOLS: dict[str, dict[str, str]] = {
    "Pistols": {
        tier: f"{_GUNS_POOL_BASE}/Pistols/ItemPool_Pistols_{tier}.ItemPool_Pistols_{tier}" for tier in ALL_TIERS
    },
    "Shotguns": {
        tier: f"{_GUNS_POOL_BASE}/Shotguns/ItemPool_Shotguns_{tier}.ItemPool_Shotguns_{tier}" for tier in ALL_TIERS
    },
    "SMGs": {
        tier: f"{_GUNS_POOL_BASE}/SMG/ItemPool_SMGs_{tier}.ItemPool_SMGs_{tier}" for tier in ALL_TIERS
    },
    "SniperRifles": {
        tier: (
            f"{_GUNS_POOL_BASE}/SniperRifles/ItemPool_SnipeRifles_{tier}.ItemPool_SnipeRifles_{tier}"
            if tier in ("VeryRare", "Legendary")
            else f"{_GUNS_POOL_BASE}/SniperRifles/ItemPool_SniperRifles_{tier}.ItemPool_SniperRifles_{tier}"
        )
        for tier in ALL_TIERS
    },
    "AssaultRifles": {
        tier: f"{_GUNS_POOL_BASE}/AssaultRifles/ItemPool_AssaultRifles_{tier}.ItemPool_AssaultRifles_{tier}"
        for tier in ALL_TIERS
    },
    "HeavyWeapons": {
        tier: f"{_GUNS_POOL_BASE}/Heavy/ItemPool_Heavy_{tier}.ItemPool_Heavy_{tier}" for tier in ALL_TIERS
    },
}

ALL_COMBOS: tuple[tuple[str, str], ...] = tuple(
    (weapon_type, tier) for weapon_type in WEAPON_TYPE_FOLDERS for tier in ALL_TIERS
)

# --- Game-specific types ------------------------------------------------
# Borderlands 3 and Wonderlands share the same gun pool tree. Wonderlands
# additionally has non-gun gear with its own ItemPool_<Type>_All pool.
_LOOT_BASE = "/Game/GameData/Loot/ItemPools"
WL_GEAR_ALL_POOLS: dict[str, str] = {
    "Melee": f"{_LOOT_BASE}/Melee/ItemPool_Melee_All.ItemPool_Melee_All",
    "Armor": f"{_LOOT_BASE}/Armor/ItemPool_Armor_All.ItemPool_Armor_All",
    "Rings": f"{_LOOT_BASE}/Rings/ItemPool_Rings_All.ItemPool_Rings_All",
    "Amulets": f"{_LOOT_BASE}/Amulets/ItemPool_Amulets_All.ItemPool_Amulets_All",
    "Spells": f"{_LOOT_BASE}/SpellMods/ItemPool_Spells_All.ItemPool_Spells_All",
}


def _is_wonderlands() -> bool:
    # _detect_game_name lives in the package __init__ (the Game setting, else
    # auto-detect); imported lazily because __init__ imports this module.
    try:
        from . import _detect_game_name

        return "wonderlands" in _detect_game_name().lower()
    except Exception:
        return False


def available_types() -> list[str]:
    """Lockable types for the current game: the six guns, plus Wonderlands gear."""
    types = list(WEAPON_TYPE_FOLDERS)
    if _is_wonderlands():
        types.extend(WL_GEAR_ALL_POOLS)
    return types


# --- Name parsing -------------------------------------------------------
def _normalize_type_name(name: str) -> str | None:
    wanted = "".join(name.split()).lower()
    for known in WEAPON_TYPE_FOLDERS:
        if known.lower() == wanted:
            return known
    return None


def _normalize_tier_name(name: str) -> str | None:
    return TIER_ALIASES.get(" ".join(name.split()).lower())


def parse_gun_item_name(name: str) -> tuple[str, str | None, str | None] | None:
    """Turns an AP item name into ("rarity"|"type"|"combo", rarity, type)."""
    text = name.strip()
    low = text.lower()
    if low.endswith(" rarity"):
        tier = _normalize_tier_name(text[: -len(" rarity")])
        if tier is not None:
            return "rarity", tier, None
        return None
    if low.endswith(" unlock"):
        weapon_type = _normalize_type_name(text[: -len(" unlock")])
        if weapon_type is not None:
            return "type", None, weapon_type
        return None
    # Combo names are "<rarity> <weapon type>", e.g. "Common Sniper Rifles".
    parts = text.split(" ", 1)
    if len(parts) == 2:
        tier = _normalize_tier_name(parts[0])
        weapon_type = _normalize_type_name(parts[1])
        if tier is not None and weapon_type is not None:
            return "combo", tier, weapon_type
    return None


# --- Lock state ---------------------------------------------------------
def _combo_allowed(weapon_type: str, tier: str) -> bool:
    if _gun_mode == MODE_NONE:
        return True
    if weapon_type in _manual_locked_types:
        return False
    if _gun_mode == MODE_RARITY:
        return tier in _unlocked_rarities
    if _gun_mode == MODE_TYPE:
        return weapon_type in _unlocked_types
    if _gun_mode == MODE_BOTH_SEPARATE:
        return weapon_type in _unlocked_types and tier in _unlocked_rarities
    if _gun_mode == MODE_BOTH_TOGETHER:
        return (weapon_type, tier) in _unlocked_combos
    return True


def _apply_mode() -> None:
    global _apply_pending, _state_logged
    _apply_pending = True
    _state_logged = False


def reset_gun_locks() -> None:
    """Start a new connect. The next game tick removes any old locks."""
    global _gun_mode, _state_logged
    _gun_mode = MODE_NONE
    _unlocked_types.clear()
    _unlocked_rarities.clear()
    _unlocked_combos.clear()
    _manual_locked_types.clear()
    _gun_item_info.clear()
    _pending_item_ids.clear()
    _state_logged = False
    _apply_pending = bool(_applied)


def apply_gun_slot_data(slot_data: dict | None) -> None:
    """Reads the gun lock mode and item ids sent by the apworld."""
    global _gun_mode
    data = slot_data or {}
    mode = data.get("gun_locks")
    if mode is None:
        options = data.get("options")
        if isinstance(options, dict):
            mode = options.get("gun_locks")
    try:
        _gun_mode = int(mode)
    except (TypeError, ValueError):
        _gun_mode = MODE_NONE
    if _gun_mode not in MODE_NAMES:
        _gun_mode = MODE_NONE

    _unlocked_types.clear()
    _unlocked_rarities.clear()
    _unlocked_combos.clear()
    _manual_locked_types.clear()
    _gun_item_info.clear()
    _pending_item_ids.clear()

    items = data.get("gun_items")
    if isinstance(items, dict):
        for item_id, info in items.items():
            try:
                key = int(item_id)
            except (TypeError, ValueError):
                continue
            if isinstance(info, dict):
                _gun_item_info[key] = info

    # Unlock the starting items. The server also sends them in ReceivedItems;
    # already-unlocked state makes the second pass harmless.
    starting = data.get("gun_starting")
    if isinstance(starting, (list, tuple, set)):
        from .utils import queue_item_message

        for item_id in starting:
            try:
                label = _unlock_item(int(item_id), notify=True)
            except (TypeError, ValueError):
                continue
            if label:
                queue_item_message(label)

    _apply_mode()
    log(
        f"<gun> mode {MODE_NAMES.get(_gun_mode, _gun_mode)}; "
        f"{len(_unlocked_types)} type(s), {len(_unlocked_rarities)} rarity(ies), "
        f"{len(_unlocked_combos)} combo(s) open"
    )


def set_item_names(names: dict[int, str]) -> None:
    """DataPackage item names, for seeds that do not send gun_items."""
    _item_names.update(names)
    pending = list(_pending_item_ids)
    _pending_item_ids.clear()
    if not pending:
        return
    from .utils import queue_item_message

    for item_id in pending:
        label = _unlock_item(item_id, notify=True)
        if label:
            queue_item_message(label)


def _apply_unlock(kind: str, tier: str | None, weapon_type: str | None) -> bool:
    if kind == "rarity" and tier is not None:
        return _add_rarity(tier)
    if kind == "type" and weapon_type is not None:
        return _add_type(weapon_type)
    if kind == "combo" and tier is not None and weapon_type is not None:
        return _add_combo(weapon_type, tier)
    return False


def _add_rarity(tier: str) -> bool:
    if _gun_mode in (MODE_NONE, MODE_TYPE):
        return False
    if tier in _unlocked_rarities:
        return False
    # The rarity is stored even when no type is open yet. It takes effect as
    # soon as a type item arrives, and the HUD should still show this item.
    _unlocked_rarities.add(tier)
    _apply_mode()
    log(f"<gun> unlocked {tier} rarity")
    return True


def _add_type(weapon_type: str) -> bool:
    if _gun_mode in (MODE_NONE, MODE_RARITY):
        return False
    if weapon_type in _unlocked_types:
        return False
    _unlocked_types.add(weapon_type)
    _manual_locked_types.discard(weapon_type)
    _apply_mode()
    log(f"<gun> unlocked {weapon_type}")
    return True


def _add_combo(weapon_type: str, tier: str) -> bool:
    if _gun_mode != MODE_BOTH_TOGETHER:
        return False
    key = (weapon_type, tier)
    if key in _unlocked_combos:
        return False
    _unlocked_combos.add(key)
    _apply_mode()
    log(f"<gun> unlocked {tier} {weapon_type}")
    return True


def _unlock_item(item_id: int, notify: bool = True) -> str | None:
    """Unlocks one AP item. Returns a HUD label only if state changed."""
    info = _gun_item_info.get(item_id)
    if isinstance(info, dict):
        kind = str(info.get("kind", "")).lower()
        tier = _normalize_tier_name(str(info.get("rarity", ""))) if info.get("rarity") else None
        weapon_type = _normalize_type_name(str(info.get("type", ""))) if info.get("type") else None
        label = str(info.get("name") or f"item {item_id}")
        if _apply_unlock(kind, tier, weapon_type) and notify:
            return label
        return None

    name = _item_names.get(item_id)
    if name is None:
        if item_id not in _pending_item_ids:
            _pending_item_ids.append(item_id)
        return None
    parsed = parse_gun_item_name(name)
    if parsed is None:
        return None
    kind, tier, weapon_type = parsed
    if _apply_unlock(kind, tier, weapon_type) and notify:
        return name
    return None


def handle_gun_item_received(item_id: object) -> str | None:
    try:
        key = int(item_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return _unlock_item(key, notify=True)


# --- Pool mutation ------------------------------------------------------
# key: (pool path, entry index) -> original (attribute, constant, scale)
_weight_cache: dict[tuple[str, int], tuple[object, float, float]] = {}
_applied: dict[tuple[str, str], bool] = {}
_last_apply_attempt = 0.0
_apply_retry_seconds = 1.0


def _balanced_item_pool_name(entry) -> str | None:
    # Matches the pool a BalancedItems entry points at BY NAME rather than
    # object identity. Identity comparison on wrapped UObjects is not
    # reliable in this SDK; str() is used elsewhere in this mod.
    pool_ref = entry.ItemPoolData
    if pool_ref is None:
        return None
    text = str(pool_ref)
    if "'" in text:
        text = text.split("'", 1)[1].rstrip("'")
    return text.rsplit(".", 1)[-1]


def _set_entry_weight(pool_path: str, entry_index: int, entry, locked: bool) -> None:
    key = (pool_path, entry_index)
    if locked:
        if key not in _weight_cache:
            _weight_cache[key] = (
                entry.Weight.BaseValueAttribute,
                entry.Weight.BaseValueConstant,
                entry.Weight.BaseValueScale,
            )
        entry.Weight.BaseValueAttribute = None
        entry.Weight.BaseValueConstant = 0
        entry.Weight.BaseValueScale = 0
    else:
        cached = _weight_cache.get(key)
        if cached is not None:
            entry.Weight.BaseValueAttribute, entry.Weight.BaseValueConstant, entry.Weight.BaseValueScale = cached


def _set_pool_entries_locked(pool_path: str, locked: bool) -> bool:
    """Zero or restore every entry in one item pool. False if not loaded yet."""
    pool = unrealsdk.find_object("ItemPoolData", pool_path)
    if pool is None:
        return False
    for index, entry in enumerate(pool.BalancedItems):
        key = (pool_path, index)
        if locked:
            _set_entry_weight(pool_path, index, entry, True)
        elif key in _weight_cache:
            _set_entry_weight(pool_path, index, entry, False)
    return True


def _set_parent_reference_locked(tier: str, weapon_type: str, locked: bool) -> bool:
    """Zero/restore the type entry inside ItemPool_Guns_<Tier>."""
    parent_path = RARITY_POOLS[tier]
    parent = unrealsdk.find_object("ItemPoolData", parent_path)
    if parent is None:
        return False
    target_name = WEAPON_TYPE_SUBPOOLS[weapon_type][tier].rsplit(".", 1)[-1]
    for index, entry in enumerate(parent.BalancedItems):
        if _balanced_item_pool_name(entry) != target_name:
            continue
        _set_entry_weight(parent_path, index, entry, locked)
        return True
    return False


def apply_gun_locks(force: bool = False) -> None:
    """Applies the current lock state from the game thread."""
    global _apply_pending, _state_logged, _last_apply_attempt
    if not _apply_pending and not force:
        return

    import time

    now = time.monotonic()
    if not force and now - _last_apply_attempt < _apply_retry_seconds:
        return
    _last_apply_attempt = now

    if _gun_mode == MODE_NONE and not _applied and not _weight_cache:
        _apply_pending = False
        return

    newly_locked = 0
    newly_open = 0
    pending = 0
    for weapon_type, tier in ALL_COMBOS:
        locked = not _combo_allowed(weapon_type, tier)
        key = (weapon_type, tier)
        if not force and _applied.get(key) == locked:
            continue
        pool_path = WEAPON_TYPE_SUBPOOLS[weapon_type][tier]
        leaf_ok = _set_pool_entries_locked(pool_path, locked)
        if locked:
            # The parent references are loaded before the type pools, so block
            # this route right away even if the type pool is still loading.
            _set_parent_reference_locked(tier, weapon_type, True)
        elif leaf_ok:
            _set_parent_reference_locked(tier, weapon_type, False)
        if not leaf_ok:
            pending += 1
            continue
        _applied[key] = locked
        if locked:
            newly_locked += 1
        else:
            newly_open += 1

    if newly_locked or newly_open:
        # Do not log every tick while a pool is still loading.
        log(
            f"<gun> locks applied: {newly_locked} newly locked, {newly_open} newly open "
            f"(mode {MODE_NAMES.get(_gun_mode, _gun_mode)})"
        )

    if pending == 0:
        _apply_pending = False
        if not _state_logged:
            _state_logged = True
            open_count = sum(1 for combo in ALL_COMBOS if _combo_allowed(*combo))
            log(
                f"<gun> state active for {MODE_NAMES.get(_gun_mode, _gun_mode)}: "
                f"{open_count}/{len(ALL_COMBOS)} gun combo(s) allowed"
            )



def _set_gear_pool_locked(pool_path: str, locked: bool) -> bool:
    """Zero (or restore) every entry's weight in a Wonderlands gear pool."""
    pool = unrealsdk.find_object("ItemPoolData", pool_path)
    if pool is None:
        log(f"<gun> pool not found: {pool_path}")
        return False
    for index, entry in enumerate(pool.BalancedItems):
        _set_entry_weight(pool_path, index, entry, locked)
    log(f"<gun> {'zeroed' if locked else 'restored'} {len(pool.BalancedItems)} entries in {pool_path.rsplit('.', 1)[-1]}")
    return True


def unlock_weapon_type(weapon_type: str) -> None:
    if weapon_type in WL_GEAR_ALL_POOLS:
        _unlocked_types.add(weapon_type)
        _set_gear_pool_locked(WL_GEAR_ALL_POOLS[weapon_type], False)
        log(f"<gun> unlocked {weapon_type}")
        return
    _manual_locked_types.discard(weapon_type)
    _add_type(weapon_type)


def lock_weapon_type(weapon_type: str) -> None:
    if weapon_type in WL_GEAR_ALL_POOLS:
        _set_gear_pool_locked(WL_GEAR_ALL_POOLS[weapon_type], True)
        log(f"<gun> locked {weapon_type}")
        return
    _manual_locked_types.add(weapon_type)
    _apply_mode()
    log(f"<gun> locked {weapon_type}")


def unlock_rarity(tier: str) -> None:
    _manual_rarity_locks.discard(tier)
    if not _manual_rarity_locks:
        global _rarity_hook_enabled
        _rarity_hook_enabled = False
    log(f"<rarity> unlocked {tier} (manual global lock)")


def lock_rarity(tier: str) -> None:
    global _rarity_hook_enabled
    _manual_rarity_locks.add(tier)
    _rarity_hook_enabled = True
    log(f"<rarity> locked {tier} (manual global lock)")


@hook("/Script/GbxGameSystemCore.GbxAttributeFunctionLibrary:GetValueOfAttribute", Type.PRE)
def _on_get_value_of_attribute(
    obj: UObject,
    args: WrappedStruct,
    ret,
    func: BoundFunction,
) -> tuple[type[Block], float] | None:
    if not _rarity_hook_enabled:
        return None
    attribute = str(args.Attribute)

    if "LocalRarityModifier" in attribute:
        match = _LOCAL_RARITY_RE.search(attribute)
        if match is not None:
            tier = match.group(1)
            if tier in ("Epic",):
                tier = "VeryRare"
            if attribute not in _seen_attributes:
                _seen_attributes.add(attribute)
                log(
                    f"<rarity> saw attribute {attribute} "
                    f"(tier {tier}, {'LOCKED' if tier in _manual_rarity_locks else 'open'})"
                )
            if tier in _manual_rarity_locks:
                return Block, 0.0
        return None

    return None


def _normalize(tier: str) -> str | None:
    return _normalize_tier_name(tier)


def _normalize_weapon_type(weapon_type: str) -> str | None:
    for known in available_types():
        if known.lower() == weapon_type.lower():
            return known
    return None


@command(description="Unlock a rarity's drops for testing (Common/Uncommon/Rare/VeryRare/Legendary)")
def ap_unlock_rarity(args: argparse.Namespace) -> None:
    tier = _normalize(args.tier)
    if tier is None:
        log(f"<rarity> unknown tier {args.tier!r} - use one of {', '.join(ALL_TIERS)}")
        return
    unlock_rarity(tier)


ap_unlock_rarity.add_argument("tier", help="Common, Uncommon, Rare, VeryRare or Legendary")


@command(description="Lock a rarity's drops for testing (Common/Uncommon/Rare/VeryRare/Legendary)")
def ap_lock_rarity(args: argparse.Namespace) -> None:
    tier = _normalize(args.tier)
    if tier is None:
        log(f"<rarity> unknown tier {args.tier!r} - use one of {', '.join(ALL_TIERS)}")
        return
    lock_rarity(tier)


ap_lock_rarity.add_argument("tier", help="Common, Uncommon, Rare, VeryRare or Legendary")


@command(description="Show which rarities are currently locked")
def ap_rarities(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    uses_rarity = _gun_mode in (MODE_RARITY, MODE_BOTH_SEPARATE)
    for tier in ALL_TIERS:
        manual = "LOCKED" if tier in _manual_rarity_locks else "open"
        if uses_rarity:
            ap = "open" if tier in _unlocked_rarities else "LOCKED"
        else:
            ap = "not used"
        log(f"<rarity> {tier}: manual {manual}, AP {ap}")


@command(description="Unlock a weapon type's drops for testing (Pistols/Shotguns/SMGs/SniperRifles/AssaultRifles/HeavyWeapons)")
def ap_unlock_type(args: argparse.Namespace) -> None:
    weapon_type = _normalize_weapon_type(args.weapon_type)
    if weapon_type is None:
        log(f"<gun> unknown type {args.weapon_type!r} - use one of {', '.join(available_types())}")
        return
    unlock_weapon_type(weapon_type)


ap_unlock_type.add_argument("weapon_type", help="Pistols, Shotguns, SMGs, SniperRifles, AssaultRifles, HeavyWeapons - or on Wonderlands also Melee, Armor, Rings, Amulets, Spells")


@command(description="Lock a weapon type's drops for testing (Pistols/Shotguns/SMGs/SniperRifles/AssaultRifles/HeavyWeapons)")
def ap_lock_type(args: argparse.Namespace) -> None:
    weapon_type = _normalize_weapon_type(args.weapon_type)
    if weapon_type is None:
        log(f"<gun> unknown type {args.weapon_type!r} - use one of {', '.join(available_types())}")
        return
    lock_weapon_type(weapon_type)


ap_lock_type.add_argument("weapon_type", help="Pistols, Shotguns, SMGs, SniperRifles, AssaultRifles, HeavyWeapons - or on Wonderlands also Melee, Armor, Rings, Amulets, Spells")


def gun_status_lines() -> list[str]:
    """Human-readable gun unlock state for the AP tab."""
    def names(items: list[str]) -> str:
        return ", ".join(items) if items else "none"

    lines = [f"Guns: {MODE_NAMES.get(_gun_mode, _gun_mode)}"]
    if _gun_mode == MODE_NONE:
        lines.append("All gun drops are open.")
        return lines
    if _gun_mode in (MODE_RARITY, MODE_BOTH_SEPARATE):
        open_tiers = [tier for tier in ALL_TIERS if tier in _unlocked_rarities]
        closed_tiers = [tier for tier in ALL_TIERS if tier not in _unlocked_rarities]
        lines.append(f"Rarities open: {names(open_tiers)}")
        lines.append(f"Rarities locked: {names(closed_tiers)}")
    if _gun_mode in (MODE_TYPE, MODE_BOTH_SEPARATE):
        types = available_types()
        open_types = [weapon_type for weapon_type in types if weapon_type in _unlocked_types]
        closed_types = [weapon_type for weapon_type in types if weapon_type not in _unlocked_types]
        lines.append(f"Types open: {names(open_types)}")
        lines.append(f"Types locked: {names(closed_types)}")
    if _gun_mode == MODE_BOTH_TOGETHER:
        open_combos = [
            tier + " " + weapon_type
            for weapon_type, tier in sorted(
                _unlocked_combos,
                key=lambda pair: (pair[0], ALL_TIERS.index(pair[1])),
            )
        ]
        closed_combos = [
            tier + " " + weapon_type
            for weapon_type, tier in sorted(
                set(ALL_COMBOS) - _unlocked_combos,
                key=lambda pair: (pair[0], ALL_TIERS.index(pair[1])),
            )
        ]
        lines.append(f"Gun combos open: {len(open_combos)}/{len(ALL_COMBOS)}")
        lines.append(f"Open ({len(open_combos)}):")
        lines.extend(f"- {combo}" for combo in open_combos)
        lines.append(f"Locked ({len(closed_combos)}):")
        lines.extend(f"- {combo}" for combo in closed_combos)
    return lines


@command(description="Show the gun lock mode and which gun combos are open")
def ap_types(args: argparse.Namespace) -> None:  # noqa: ARG001 - required by command signature
    log(f"<gun> mode: {MODE_NAMES.get(_gun_mode, _gun_mode)}")
    for weapon_type in available_types():
        if weapon_type in WL_GEAR_ALL_POOLS:
            log(f"<gun> {weapon_type}: {'open' if weapon_type in _unlocked_types else 'LOCKED'} (Wonderlands gear)")
            continue
        open_tiers = [tier for tier in ALL_TIERS if _combo_allowed(weapon_type, tier)]
        log(f"<gun> {weapon_type}: {', '.join(open_tiers) if open_tiers else 'LOCKED'}")
