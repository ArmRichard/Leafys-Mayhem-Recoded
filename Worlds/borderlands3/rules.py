from typing import TYPE_CHECKING

from worlds.generic.Rules import add_rule

from .locations import (AREA_PARENTS, UNLOCKED_AREAS, area_item_name,
                        areas_with_checks)
from .regions import area_entrance_name, dlc_containers, nearest_parent

if TYPE_CHECKING:
    from . import Borderlands3World


def set_rules(world: "Borderlands3World"):
    player = world.player
    multiworld = world.multiworld

    containers = dlc_containers(world)
    if world.options.area_locks.value:
        for area in areas_with_checks(world):
            if area in UNLOCKED_AREAS:
                continue
            item = area_item_name(area)
            parent = nearest_parent(world, AREA_PARENTS.get(area), containers)
            add_rule(
                multiworld.get_entrance(area_entrance_name(area, parent), player),
                lambda state, item=item: state.has(item, player),
            )

    # Win when every goal location is reachable/checked.
    goal_locations = [multiworld.get_location(name, player) for name in world.goal_locations]
    multiworld.completion_condition[player] = lambda state: all(
        state.can_reach_location(loc.name, player) for loc in goal_locations
    )
