from typing import NamedTuple, Optional
from BaseClasses import Location, Item, ItemClassification


class Borderlands3Location(Location):
    game = "Borderlands 3"


class Borderlands3Item(Item):
    game = "Borderlands 3"


class ItemData(NamedTuple):
    ap_code: Optional[int]
    classification: ItemClassification


class LocData(NamedTuple):
    ap_code: int            # integer id Archipelago uses
    game_name: str          # in-game name the mod reports, e.g. 'Kill: Shiv'
    region: str = "World"   # region that holds the location
    category: str = "kill"  # kill, mission_main or mission_side
    dlc: bool = False       # True for DLC missions
