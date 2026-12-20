import logging
from typing import Dict, List

from BaseClasses import Item, Tutorial
from Options import OptionError
from worlds.AutoWorld import World, WebWorld

from .locations import (AREA_DLC, COVENANT_PASS, DEFAULT_GOAL, UNLOCKED_AREAS,
                        area_item_name, areas_with_checks, get_game_name_to_id,
                        get_location_names, is_valid_location, location_table)
from .items import (area_items, combo_items, create_item, create_itempool,
                    item_table, rarity_items, starting_items, weapon_items)
from .options import Borderlands3Options, MissionChecks, option_groups
from .regions import create_regions
from .rules import set_rules


class Borderlands3Web(WebWorld):
    theme = "partyTime"
    option_groups = option_groups
    tutorials = [Tutorial(
        "Multiworld Setup Guide",
        "A guide to setting up Borderlands 3 for Archipelago.",
        "English",
        "setup_en.md",
        "setup/en",
        ["OnlyLeafeon"]
    )]


class Borderlands3World(World):
    """
    Borderlands 3 is a looter-shooter. Bosses, hunts, unique enemies and missions
    are checks, and gun rarities and weapon types arrive as items from a multiworld.
    """

    game = "Borderlands 3"
    item_name_to_id = {name: data.ap_code for name, data in item_table.items()}
    location_name_to_id = get_location_names()
    options_dataclass = Borderlands3Options
    options: Borderlands3Options
    web = Borderlands3Web()

    goal_locations: List[str]

    def generate_early(self):
        chosen = [n for n in self.options.goal.value if n in location_table]
        self.goal_locations = sorted(chosen) if chosen else [DEFAULT_GOAL]

        if not self.options.kill_checks.value and self.options.mission_checks.value == MissionChecks.option_none:
            raise OptionError(
                "Borderlands 3: no checks are enabled. Turn on Kill Checks or Mission Checks."
            )

        # Area locks need a check the player can reach from the start to hold
        # The Droughts Access. If options leave no Covenant Pass check, turn them off.
        if self.options.area_locks.value:
            starting_checks = [
                name for name, data in location_table.items()
                if data.region == COVENANT_PASS and is_valid_location(self, name)
            ]
            if not starting_checks:
                self.options.area_locks.value = 0
                logging.warning(
                    "Borderlands 3: no Covenant Pass check is enabled, so area locks are off for this seed."
                )

        for name in starting_items(self):
            self.multiworld.push_precollected(self.create_item(name))

    def create_regions(self):
        create_regions(self)

    def create_items(self):
        self.multiworld.itempool += create_itempool(self)

    def create_item(self, name: str) -> Item:
        return create_item(self, name)

    def get_filler_item_name(self) -> str:
        return "Money Bag"

    def set_rules(self):
        set_rules(self)

    def fill_slot_data(self) -> Dict[str, object]:
        data: Dict[str, object] = {
            "options": {
                "goal": self.goal_locations,
                "kill_checks": self.options.kill_checks.value,
                "mission_checks": self.options.mission_checks.value,
                "dlc_checks": self.options.dlc_checks.value,
                "gun_locks": self.options.gun_locks.value,
                "area_locks": self.options.area_locks.value,
            },
            "Seed": self.multiworld.seed_name,
            "Slot": self.multiworld.player_name[self.player],
            # in-game identifier -> AP location id, so the mod can send integer ids
            "location_ids": get_game_name_to_id(),
            # map -> DLC group, so the mod can show the DLC groups in ap_areas
            "area_groups": dict(AREA_DLC),
            "area_locks": bool(self.options.area_locks.value),
            "gun_locks": int(self.options.gun_locks.value),
            "gun_items": self._gun_item_info(),
            "gun_starting": self._gun_starting_ids(),
        }
        if self.options.area_locks.value:
            # AP item id -> area name, so the mod knows which item opens which area
            data["area_unlocks"] = {
                str(area_items[area_item_name(area)].ap_code): area
                for area in areas_with_checks(self) if area not in UNLOCKED_AREAS
            }
        return data

    def _gun_item_info(self) -> Dict[str, Dict[str, object]]:
        """AP item id -> what that gun unlock opens. The mod reads this."""
        info: Dict[str, Dict[str, object]] = {}
        for name, item in rarity_items.items():
            info[str(item.ap_code)] = {
                "name": name,
                "kind": "rarity",
                "rarity": name[: -len(" Rarity")],
                "type": None,
            }
        for name, item in weapon_items.items():
            info[str(item.ap_code)] = {
                "name": name,
                "kind": "type",
                "rarity": None,
                "type": name[: -len(" Unlock")],
            }
        for name, item in combo_items.items():
            rarity, weapon_type = name.split(" ", 1)
            info[str(item.ap_code)] = {
                "name": name,
                "kind": "combo",
                "rarity": rarity,
                "type": weapon_type,
            }
        return info

    def _gun_starting_ids(self) -> List[int]:
        names = set(rarity_items) | set(weapon_items) | set(combo_items)
        gun_ids = {item_table[name].ap_code for name in names}
        return [
            int(item.code)
            for item in self.multiworld.precollected_items[self.player]
            if item.code in gun_ids
        ]
