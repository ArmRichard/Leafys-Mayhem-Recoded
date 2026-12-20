from typing import TYPE_CHECKING, Dict, Iterable, Optional, Set

from BaseClasses import Region

from .Types import Borderlands3Location
from .locations import (AREA_PARENTS, DLC_GROUPS, DLC_HUB, MENU, THE_DROUGHTS, WORLD,
                        areas_with_checks, dlc_groups_with_checks, is_valid_location,
                        location_table, region_has_checks)

if TYPE_CHECKING:
    from . import Borderlands3World


def area_entrance_name(area: str, parent: Optional[str]) -> str:
    return f"{parent or MENU} -> {area}"


def dlc_containers(world: "Borderlands3World") -> Set[str]:
    """DLC regions that hold checks: the DLC hub and each open DLC group."""
    groups = dlc_groups_with_checks(world)
    if not groups:
        return set()
    return {DLC_HUB, *groups}


def nearest_parent(world: "Borderlands3World", parent: Optional[str],
                   containers: Optional[Iterable[str]] = None) -> Optional[str]:
    """Walk up the tree until the parent region has a check or is a DLC branch."""
    active = set(areas_with_checks(world)) | set(containers or ())
    seen: set[str] = set()
    while parent is not None and parent not in active:
        if parent in seen:
            return None
        seen.add(parent)
        parent = AREA_PARENTS.get(parent)
    return parent


# Regions organise locations; item gates go in rules.py.
# Covenant Pass is always open. Every other map connects from its story parent,
# so a key cannot open a map you cannot reach yet: the seed follows the story
# order instead of asking for a late map on the first sphere.
# Each DLC is its own branch under the DLC hub, so no base-game map depends on a
# DLC map and the two stay apart in the region tree.
def create_regions(world: "Borderlands3World"):
    menu = create_region(world, MENU)
    active = areas_with_checks(world)
    regions: Dict[str, Region] = {area: create_region(world, area) for area in active}

    containers = dlc_containers(world)
    groups = [group for group in DLC_GROUPS if group in containers]
    hub = create_region(world, DLC_HUB) if groups else None
    group_regions: Dict[str, Region] = {group: create_region(world, group) for group in groups}

    for area in active:
        parent = nearest_parent(world, AREA_PARENTS.get(area), containers)
        if parent == DLC_HUB and hub is not None:
            source = hub
        elif parent in group_regions:
            source = group_regions[parent]
        else:
            source = regions.get(parent, menu)
        source.connect(regions[area], area_entrance_name(area, parent))

    if region_has_checks(world, WORLD):
        parent = nearest_parent(world, THE_DROUGHTS)
        source = regions.get(parent, menu)
        source.connect(create_region(world, WORLD), area_entrance_name(WORLD, parent))

    if hub is not None:
        parent = nearest_parent(world, THE_DROUGHTS)
        source = regions.get(parent, menu)
        source.connect(hub, area_entrance_name(DLC_HUB, parent))
        for group in groups:
            hub.connect(group_regions[group], area_entrance_name(group, DLC_HUB))


def create_region(world: "Borderlands3World", name: str) -> Region:
    reg = Region(name, world.player, world.multiworld)

    for key, data in location_table.items():
        if data.region == name and is_valid_location(world, key):
            reg.locations.append(Borderlands3Location(world.player, key, data.ap_code, reg))

    world.multiworld.regions.append(reg)
    return reg
