from dataclasses import dataclass
from Options import Choice, OptionGroup, OptionSet, PerGameCommonOptions, StartInventoryPool, Toggle
from .locations import location_table


class Goal(OptionSet):
    """
    Locations that must all be checked to complete your game.
    Leave empty to use the default goal (Taking Flight).
    """
    display_name = "Goal"
    valid_keys = sorted(location_table.keys())
    default = frozenset()


class KillChecks(Toggle):
    """Add boss, hunt, unique enemy, assassination, bounty and raid kills as checks."""
    display_name = "Kill Checks"
    default = 1


class MissionChecks(Choice):
    """Add missions as checks to the game."""
    display_name = "Mission Checks"
    option_none = 0
    option_main_only = 1
    option_side_only = 2
    option_all = 3
    default = 3


class DLCChecks(Toggle):
    """Add DLC kills and missions. Turn off for a base-game-only seed."""
    display_name = "DLC Checks"
    default = 1


class AreaLocks(Toggle):
    """
    Lock every map until its own Access item arrives.
    Covenant Pass and the two event maps are always open. Base game maps connect
    from their story parent, so they open in story order. Each DLC is its own
    branch, so DLC maps never block the base game. Maps with no enabled check get
    no item and are never locked by the mod.
    """
    display_name = "Area Locks"
    default = 1


class Gunlocks(Choice):
    """
    Choose how your guns are locked.
    rarity_only: rarities are unlocked as items.
    gun_only: weapon types are unlocked as items.
    both_separately: rarities and weapon types are each their own items.
    both_together: one item per weapon type + rarity combination.
    """
    display_name = "Gun Locks"
    option_none = 0
    option_rarity_only = 1
    option_gun_only = 2
    option_both_separately = 3
    option_both_together = 4
    alias_both_seperately = 3  # old misspelling still accepted in YAMLs
    default = 4


@dataclass
class Borderlands3Options(PerGameCommonOptions):
    goal: Goal
    kill_checks: KillChecks
    mission_checks: MissionChecks
    dlc_checks: DLCChecks
    gun_locks: Gunlocks
    area_locks: AreaLocks
    start_inventory_from_pool: StartInventoryPool


option_groups = [
    OptionGroup("Game Choices", [
        Goal,
    ]),
    OptionGroup("Location Choices", [
        KillChecks,
        MissionChecks,
        DLCChecks,
    ]),
    OptionGroup("Item Choices", [
        Gunlocks,
        AreaLocks,
    ]),
]
