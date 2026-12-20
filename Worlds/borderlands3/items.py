from typing import Dict, List, TYPE_CHECKING
from BaseClasses import Item, ItemClassification

from .Types import ItemData, Borderlands3Item
from .locations import (AREAS, THE_DROUGHTS, UNLOCKED_AREAS, area_item_name,
                        areas_with_checks, get_total_locations)

if TYPE_CHECKING:
    from . import Borderlands3World

ITEM_BASE = 3_100_000

RARITIES = ["Common", "Uncommon", "Rare", "Epic", "Legendary"]
WEAPON_TYPES = ["Pistols", "Shotguns", "SMGs", "Sniper Rifles", "Assault Rifles", "Heavy Weapons"]


def _next_ids():
    n = ITEM_BASE
    while True:
        yield n
        n += 1


_ids = _next_ids()
# IDs are assigned in order, so ONLY APPEND new items at the end of a block / new blocks at the end of the file.
rarity_items: Dict[str, ItemData] = {
    f"{r} Rarity": ItemData(next(_ids), ItemClassification.progression) for r in RARITIES
}
weapon_items: Dict[str, ItemData] = {
    f"{w} Unlock": ItemData(next(_ids), ItemClassification.progression) for w in WEAPON_TYPES
}
combo_items: Dict[str, ItemData] = {
    f"{r} {w}": ItemData(next(_ids), ItemClassification.progression) for w in WEAPON_TYPES for r in RARITIES
}
filler_items: Dict[str, ItemData] = {
    "Money Bag": ItemData(next(_ids), ItemClassification.filler),
    "Eridium Bar": ItemData(next(_ids), ItemClassification.filler),
    "Ammo Pack": ItemData(next(_ids), ItemClassification.filler),
}
filler_weights = {"Money Bag": 40, "Eridium Bar": 20, "Ammo Pack": 40}

# One access item per locked map. The Droughts stays first so its id does not move.
# Covenant Pass and the event maps are always open, so they get no item.
_AREA_ITEM_ORDER: List[str] = [THE_DROUGHTS] + [
    area for area in AREAS if area not in UNLOCKED_AREAS and area != THE_DROUGHTS
]
area_item_areas: Dict[str, str] = {area_item_name(area): area for area in _AREA_ITEM_ORDER}
area_items: Dict[str, ItemData] = {
    name: ItemData(next(_ids), ItemClassification.progression) for name in area_item_areas
}


def area_items_for_pool(world: "Borderlands3World") -> List[str]:
    """Access items for the maps that hold at least one enabled check."""
    if not world.options.area_locks.value:
        return []
    return [area_item_name(area) for area in areas_with_checks(world)
            if area not in UNLOCKED_AREAS]

item_table: Dict[str, ItemData] = {
    **rarity_items,
    **weapon_items,
    **combo_items,
    **filler_items,
    **area_items,
}


def gun_lock_items(world: "Borderlands3World") -> List[str]:
    from .options import Gunlocks
    mode = world.options.gun_locks.value
    if mode == Gunlocks.option_rarity_only:
        return list(rarity_items)
    if mode == Gunlocks.option_gun_only:
        return list(weapon_items)
    if mode == Gunlocks.option_both_separately:
        return list(rarity_items) + list(weapon_items)
    if mode == Gunlocks.option_both_together:
        return list(combo_items)
    return []


def starting_items(world: "Borderlands3World") -> List[str]:
    # Guarantee the player can use at least one gun from the start when locks are on.
    from .options import Gunlocks
    mode = world.options.gun_locks.value
    start_type = world.random.choice(WEAPON_TYPES)
    items: List[str] = []
    if mode == Gunlocks.option_rarity_only:
        items.append("Common Rarity")
    elif mode == Gunlocks.option_gun_only:
        items.append(f"{start_type} Unlock")
    elif mode == Gunlocks.option_both_separately:
        items.extend(["Common Rarity", f"{start_type} Unlock"])
    elif mode == Gunlocks.option_both_together:
        items.append(f"Common {start_type}")
    return items


def create_item(world: "Borderlands3World", name: str) -> Item:
    data = item_table[name]
    return Borderlands3Item(name, data.classification, data.ap_code, world.player)


def create_itempool(world: "Borderlands3World") -> List[Item]:
    precollected = {i.name for i in world.multiworld.precollected_items[world.player]}
    area_pool = area_items_for_pool(world)
    names: List[str] = []
    names.extend(n for n in area_pool if n not in precollected)
    names.extend(n for n in gun_lock_items(world) if n not in precollected)

    total = get_total_locations(world)
    protected = set(area_pool)
    # More items than locations (e.g. everything switched off): drop random lock items so generation can't fail.
    while len(names) > total:
        removable = [n for n in names if n not in protected] or names
        if not removable:
            break
        names.remove(world.random.choice(removable))

    itempool: List[Item] = [create_item(world, n) for n in names]
    itempool += create_filler_items(world, max(0, total - len(itempool)))
    return itempool


def create_filler_items(world: "Borderlands3World", count: int) -> List[Item]:
    names = list(filler_weights)
    weights = list(filler_weights.values())
    return [create_item(world, n) for n in world.random.choices(names, weights=weights, k=count)]
