import logging
from typing import Dict, List, TYPE_CHECKING

from .Types import LocData

if TYPE_CHECKING:
    from . import Borderlands3World

# Locations come from the mod's check list (locations_bl3.json). Each block
# starts on its own base, so ONLY APPEND to the end of a block: inserting or
# reordering a row changes the ids after it and breaks seeds and the mod lookup.
KILL_BASE = 3_000_000
MAIN_MISSION_BASE = 3_001_000
SIDE_MISSION_BASE = 3_002_000
DLC_MAIN_MISSION_BASE = 3_003_000
DLC_SIDE_MISSION_BASE = 3_004_000

MENU = "Menu"
WORLD = "World"
COVENANT_PASS = "Covenant Pass"
THE_DROUGHTS = "The Droughts"


# One region per in-game map. The mod has a matching area table. The access
# item ids follow this order, so ONLY APPEND a new map to the end of the list.
AREAS: List[str] = [
    "Covenant Pass",
    "The Droughts",
    "Ascension Bluff",
    "Meridian Outskirts",
    "Meridian Metroplex",
    "Lectra City",
    "Skywell-27",
    "Atlas HQ",
    "Athenas",
    "Forgotten Basilica",
    "Floodmoor Basin",
    "The Anvil",
    "Jakobs Estate",
    "Voracious Canopy",
    "Ambermire",
    "Blackbarrel Cellars",
    "Floating Tomb",
    "Devil's Razor",
    "Splinterlands",
    "Carnivora",
    "Guts of Carnivora",
    "Cathedral of the Twin Gods",
    "The Great Vault",
    "Desolation's Edge",
    "Tazendeer Ruins",
    "Pyre of Stars",
    "Destroyer's Rift",
    "Midnight Cairn",
    "Minos Prime",
    "The Heck Hole",
    "Villa Ultraviolet",
    "Spendopticon",
    "Impound Deluxe",
    "Compactor",
    "Jack's Secret",
    "VIP Tower",
    "Skittermaw Basin",
    "Cursehaven",
    "Dustbound Archives",
    "Cankerwood",
    "Negul Neshai",
    "Heart's Desire",
    "Blastplains",
    "Ashfall Peaks",
    "Obsidian Forest",
    "Bloodsun Canyon",
    "Crater's Edge",
    "Castle Crimson",
    "Sapphire Run",
    "Benediction of Pain",
    "Vaulthalla",
    "Eschaton Row",
    "Enoch's Grove",
    "Karass Canyon",
    "Scryer's Crypt",
    "Stormblind Complex",
    "Darkthirst Dominion",
]

# Each DLC is its own branch of the map tree. The maps inside a DLC keep their
# story order. The branch sits under one DLC hub, so no base-game map depends on
# a DLC map. Region names only; they are not location names.
DLC_HUB = "DLC"
DLC_GROUPS: Dict[str, List[str]] = {
    "Handsome Jackpot": [
        "Spendopticon", "Impound Deluxe", "Compactor", "Jack's Secret", "VIP Tower",
    ],
    "Guns, Love, and Tentacles": [
        "Skittermaw Basin", "Cursehaven", "Dustbound Archives", "Cankerwood",
        "Negul Neshai", "Heart's Desire",
    ],
    "Bounty of Blood": [
        "Blastplains", "Ashfall Peaks", "Obsidian Forest", "Bloodsun Canyon",
        "Crater's Edge",
    ],
    "Psycho Krieg": [
        "Castle Crimson", "Sapphire Run", "Benediction of Pain", "Vaulthalla",
    ],
    "Designer's Cut": ["Stormblind Complex"],
    "Director's Cut": [
        "Eschaton Row", "Enoch's Grove", "Karass Canyon", "Scryer's Crypt",
        "Darkthirst Dominion",
    ],
}
AREA_DLC: Dict[str, str] = {
    area: group for group, areas in DLC_GROUPS.items() for area in areas
}

# Kill checks grouped by map. Grouping by area keeps the table short and makes
# a wrong map easy to spot next to the others on the same map.
_KILL_GROUPS: Dict[str, List[str]] = {
    "Covenant Pass": ["Boss: Shiv"],
    "The Droughts": [
        "Boss: Mouthpiece", "Unique: Under Taker", "Unique: Truffllemunch",
        "Unique: Buttmunch", "Unique: Mincemeat", "Unique: The Holy Dumptruck",
        "Unique: Demoskaggon", "Hunt: Lavender Crawly",
    ],
    "Ascension Bluff": ["Hunt: Skrakk"],
    "Meridian Outskirts": ["Unique: Max", "Unique: Rax", "Unique: Borman Nates"],
    "Meridian Metroplex": [
        "Boss: Gigamind", "Unique: Archer Rowe", "Assassination: Baron Noggin",
    ],
    "Athenas": ["Boss: Captain Traunt", "Hunt: Chupacabratch", "Unique: Private Beans"],
    "Lectra City": [
        "Unique: Tumorhead", "Assassination: Judge Hightower", "Unique: Urist McEnforcer",
        "Unique: One Punch", "Unique: Wick", "Unique: Warty", "Boss: Killavolt",
    ],
    "Skywell-27": ["Boss: Katagawa-Ball", "Assassination: Handsome Jackie", "Unique: Dinklebot"],
    "Atlas HQ": [
        "Boss: Katagawa Jr.", "Unique: Red Power Trooper", "Unique: Black Power Trooper",
        "Unique: Yellow Power Trooper", "Unique: Blue Power Trooper",
    ],
    "Forgotten Basilica": ["Boss: The Rampager"],
    "Floodmoor Basin": [
        "Unique: Turnkey Tim", "Hunt: Indo Tyrant", "Unique: Artemis",
        "Unique: Muldock the Anointed", "Hunt: Chonk Stomp",
    ],
    "The Anvil": [
        "Unique: Anointed X-4", "Unique: Anointed X-2", "Unique: Anointed X-3",
        "Assassination: Mother of Grogans", "Assassination: Sky Bullies",
        "Unique: Anointed Alpha", "Boss: Warden",
    ],
    "Jakobs Estate": [
        "Unique: Azalea", "Unique: El Dragon Jr.", "Boss: Billy the Anointed",
        "Assassination: Heckle & Hyde",
    ],
    "Voracious Canopy": [
        "Boss: GenIVIV", "Unique: King Bobo the Almighty", "Unique: Maxitrillion",
        "Hunt: Jabbermogwai",
    ],
    "Ambermire": [
        "Unique: Red Jabber", "Unique: King Gnasher", "Assassination: Psycho Billies",
        "Unique: The Unstoppable",
    ],
    "Blackbarrel Cellars": ["Boss: Aurelia"],
    "Floating Tomb": ["Boss: Graveward"],
    "Devil's Razor": [
        "Unique: Sheega", "Unique: Rohner", "Hunt: Antalope", "Assassination: Hot Karl",
    ],
    "Splinterlands": [
        "Unique: Big Donny", "Unique: The Big-D", "Unique: Vermilingua",
        "Unique: Queen Ant Wanette", "Hunt: Pheonix", "Assassination: DJ Deadsk4g",
        "Unique: Princess Tarantella ll", "Unique: Road Dog",
    ],
    "Carnivora": ["Unique: I'm Rakkman"],
    "Guts of Carnivora": ["Unique: The Tink Train", "Boss: Agonizer 9000"],
    "Cathedral of the Twin Gods": ["Unique: Rachel the Anointed", "Assassination: Crushjaw"],
    "The Great Vault": ["Boss: Troy Calypso"],
    "Desolation's Edge": ["Hunt: Blinding Banshee", "Boss: General Traunt"],
    "Tazendeer Ruins": ["Unique: Lt. Preston", "Assassination: Atomic", "Assassination: Sylestro"],
    "Pyre of Stars": ["Hunt: Brood Mother"],
    "Destroyer's Rift": ["Boss: Tyreen the Destroyer"],
    "Spendopticon": ["Killer: Junpai Goat Eater", "Killer: Evil Saint Lawrence"],
    "Impound Deluxe": ["Killer: DEGEN-3"],
    "Compactor": ["Killer: Gorgeous Armada", "Boss: Scraptrap Prime"],
    "Jack's Secret": ["Boss: Fabricator Mk II"],
    "VIP Tower": ["Killer: Loco Chantelle", "Boss: Freddie the Traitor", "Boss: Jackpot"],
    "Skittermaw Basin": ["Unique: DJ Spinsmouth", "Hunt: Yeti", "Boss: Eista"],
    "Cursehaven": ["Unique: Vincent", "Unique: Amach", "Hunt: Kritchy"],
    "Dustbound Archives": ["Boss: Empowered Scholar"],
    "Cankerwood": ["Unique: Fungal Gorger", "Hunt: Gmork", "Boss: Wendigo"],
    "Negul Neshai": [
        "Unique: Shiverous the Unscathed", "Unique: Voltborn", "Hunt: Kukuwajack",
        "Boss: Empowered Grawn",
    ],
    "Heart's Desire": [
        "Hunt: Kratch", "Unique: Tom", "Unique: Xam", "Boss: Eleanor and the Heart",
    ],
    "Blastplains": [
        "Hunt: Slithermaw", "Bounty: Adelai Bronson", "Bounty: Cal Bronson",
        "Bounty: Degan Bronson", "Bounty: Kender Bronson", "Hunt: Vorducken",
        "Bounty: Wrendon Esk", "Hunt: Ipswitch Dunne", "Hunt: Pterodomini",
    ],
    "Ashfall Peaks": [
        "Bounty: Haddon Mar", "Bounty: Lani Dixon", "Bounty: Garriden Loch",
        "Hunt: Abbadoxis", "Boss: Kormash",
    ],
    "Obsidian Forest": [
        "Hunt: Hydragoian", "Bounty: Waylon Hurd", "Hunt: Lectrikor",
        "Hunt: Lasodactyl", "Boss: Bellik Primis",
    ],
    "Bloodsun Canyon": [
        "Bounty: Jerrick Logan", "Hunt: Minosaur", "Bounty: Dickon Goyle",
        "Bounty: Caber Dowd", "Boss: Quartermaster",
    ],
    "Crater's Edge": ["Boss: Butcher Rose", "Boss: Ruiner"],
    "Castle Crimson": [
        "Unique: Spongeboss Bulletpants", "Boss: Evil Mordecai", "Boss: Evil Brick",
        "Boss: Evil Lilith",
    ],
    "Sapphire Run": ["Unique: Blackheart King", "Boss: Locomobius"],
    "Benediction of Pain": [
        "Unique: Wardwatcher Alpha", "Unique: Wardwatcher Beta", "Boss: Dr. Benedict",
    ],
    "Vaulthalla": ["Boss: Psychoreaver"],
    "Eschaton Row": ["Unique: Sumo"],
    "Enoch's Grove": ["Unique: Gravekeeper"],
    "Karass Canyon": ["Unique: Beef Plissken"],
    "Scryer's Crypt": ["Boss: The Seer"],
    "Stormblind Complex": ["Boss: Heavyweight Harker"],
    "Darkthirst Dominion": ["Raid: Hemovorous the Invincible"],
    "Midnight Cairn": ["Raid: Valkyrie Squad", "Raid: Wotan the Invincible"],
    "Minos Prime": ["Raid: Anathema", "Raid: Scourage the Invincible"],
    "The Heck Hole": ["Event: Captain Haunt"],
    "Villa Ultraviolet": [
        "Event: Tyrone Smallums", "Event: FISH SLAP!!!", "Event: The Tenderizer",
        "Event: Roaster", "Event: Franco Firewall", "Event: Josie Byte",
        "Event: Joey Ultraviolet",
    ],
}

# Missions grouped by the map they are mostly played on. A mission that spans
# two maps is filed under the map of its last objective (the boss or the vault).
_MISSION_GROUPS: Dict[str, List[str]] = {
    "Covenant Pass": ["Children of the Vault"],
    "The Droughts": [
        "From the Ground Up", "Taking Flight", "Bad Reception", "Dump on Dumptruck",
        "Powerful Connections", "Skag Dog Days", "Under Taker", "Kill Demoskaggon",
    ],
    "Ascension Bluff": [
        "Cult Following", "Golden Calves", "Head Case", "Pandora's Next Top Mouthpiece",
    ],
    "Meridian Outskirts": [
        "Hostile Takeover", "Healers and Dealers", "Maliwannabees", "Technical NOGout",
        "Kill Borman Nates",
    ],
    "Meridian Metroplex": ["Rise and Grind", "Dynasty Diner", "Raid on Maliwan"],
    "Lectra City": [
        "Kill Killavolt", "Porta Prison", "Proof of Wife", "Kill Urist McEnforcer",
        "Kill Wick and Warty",
    ],
    "Skywell-27": ["Space-Laser Tag", "Opposition Research", "Kill Dinklebot"],
    "Atlas HQ": ["Atlas, At Last", "Ratch'd Up", "Kill the Power Troopers"],
    "Athenas": ["The Impending Storm", "Holy Spirits", "Invasion of Privacy"],
    "Forgotten Basilica": ["Beneath the Meridian"],
    "Floodmoor Basin": [
        "Going Rogue", "The Guns of Reliance", "Don't Truck with Eden-6", "Get Quick, Slick",
        "Irregular Customers", "Capture the Frag", "Swamp Bro", "Raiders of the Lost Rock",
        "Dynasty Dash: Eden-6", "Dynasty Dash: Floodmoor Basin", "Kill IndoTyrant",
    ],
    "The Anvil": [
        "Hammerlocked", "Malevolent Practice", "On the Blood Path",
        "Kill the Grogans and Their Mother",
    ],
    "Jakobs Estate": ["Lair of the Harpy", "Sacked", "Witch's Brew", "Kill El Dragón Jr"],
    "Voracious Canopy": ["The Family Jewel", "Rumble In The Jungle", "Kill Maxitrillion"],
    "Ambermire": ["Sell Out", "Kill Red Jabber", "Kill The Unstoppable"],
    "Floating Tomb": ["Cold as the Grave"],
    "Devil's Razor": [
        "Baby Dancer", "Boom Boom Boomtown", "Buff Film Buff", "Childhood's End",
        "Dynasty Dash: Devil's Razor", "Dynasty Dash: Pandora", "ECHOnet Neutrality",
        "Life of the Party", "Sheega's All That", "Wildlife Conservation",
        "The Feeble and the Furious",
    ],
    "Splinterlands": [
        "The Homestead", "The Homestead (Part 2)", "The Homestead (Part 3)", "Just Desserts",
        "Kill Road Dog", "Kill Tarantella",
    ],
    "Carnivora": ["Let's Get It Vaughn", "Blood Drive", "Kill Rakkman"],
    "Guts of Carnivora": ["Angels and Speed Demons", "The Great Vault"],
    "Desolation's Edge": [
        "The First Vault Hunter", "Footsteps of Giants", "Bad Vibrations", "Cannonization",
        "Fire in the Sky", "Homeopathological", "It's Alive", "Transaction-Packed",
    ],
    "Pyre of Stars": ["In the Shadow of Starlight"],
    "Destroyer's Rift": ["Divine Retribution"],
    "Spendopticon": [
        "The Handsome Jackpot", "Playing with Fire", "The Plan", "Do it for Digby - Part 1",
        "Do it for Digby - Part 2", "Do it for Digby - Part 3", "Double Down", "Raging Bot",
        "Regaining One's Feet", "Sisterly Love", "Too Much Of A Good Thing",
    ],
    "Impound Deluxe": ["Winners and Losers", "The Great Escape"],
    "Compactor": ["One Man's Treasure", "Heart of Gold"],
    "Jack's Secret": ["Jack's Wild", "Acid Trip"],
    "VIP Tower": ["All Bets Off"],
    "Skittermaw Basin": [
        "The Party Out of Space", "Call of the Deep", "Happily Ever After", "Sinister Sounds",
        "The Proprietor: Empty Bottles", "We Slass!", "We Slass! (Part 2)",
        "We Slass! (Part 3)",
    ],
    "Cursehaven": [
        "The Shadow Over Cursehaven", "Cold Case: Buried Questions",
        "Cold Case: Restless Memories", "The Proprietor: Rare Vintage", "Kill Amach",
    ],
    "Dustbound Archives": ["The Case of Wainwright Jakobs", "The Nibblenomicon"],
    "Cankerwood": [
        "The Horror in the Woods", "Cold Case: Forgotten Answers",
        "The Great Escape (Part 2)", "Kill Fungal Gorger",
    ],
    "Negul Neshai": [
        "On the Mountain of Mayhem", "The Madness Beneath",
        "Kill Shiverous the Unscathed", "Kill Voltborn",
    ],
    "Heart's Desire": ["The Call of Gythian"],
    "Blastplains": [
        "Blood From A Stone", "Miracle Elixir Fixer", "Devil Rustlers", "Saurdew Valley",
        "Money Back Guarantee", "The Quick and the Quickerer",
    ],
    "Ashfall Peaks": [
        "The Name of the Law", "Off the Rails", "Dirty Deeds", "The Legend of McSmugger",
    ],
    "Obsidian Forest": ["Lost and Found", "Of Blood and Beans"],
    "Bloodsun Canyon": ["Where It All Started", "The Meatman Prophecy", "The Dandy and Damsel"],
    "Crater's Edge": ["Riding to Ruin"],
    "Castle Crimson": [
        "Enter the Psychoscape", "Siege of Castle Crimson", "A Good Egg", "Blast Requests",
        "Hot and Unbothered", "Laid to Rust",
    ],
    "Sapphire Run": [
        "What Love Remains", "Brainstorm", "Check, Please", "Krieg's on Parade",
        "Scratch, Don't Sniff", "That Rings a Something",
    ],
    "Benediction of Pain": [
        "Inhuman Trials", "Does a Body Good", "Don't Call it a Rorschach",
        "It's an Allegory", "Remodel Behavior",
    ],
    "Vaulthalla": ["Locus of Rage"],
    "Eschaton Row": ["Mysteriouslier: Murder on Eschaton Row"],
    "Enoch's Grove": ["Mysteriouslier: The Vanishing of Hizzen Mays"],
    "Karass Canyon": ["Mysteriouslier: Ghosts of Karass Canyon"],
    "Scryer's Crypt": ["Mysteriouslier: Horror at Scryer's Crypt"],
    "Stormblind Complex": ["Arms Race", "Arms Race: Introduction"],
    "Darkthirst Dominion": ["You. Will. Die. (Over and Over.)"],
    "Midnight Cairn": [
        "Discovery: Takedown at the Maliwan Blacksite", "Takedown at the Maliwan Blacksite",
    ],
    "Minos Prime": [
        "Discovery: Takedown at the Guardian Breach", "Takedown at the Guardian Breach",
    ],
    "The Heck Hole": [
        "Bloody Harvest: Descent into Heck", "Bloody Harvest: The Rebloodening",
    ],
    "Villa Ultraviolet": [
        "Revenge of the Cartels: Ultraviolet Nights", "Revenge of the Cartels II: The Revengening",
    ],
    "World": [
        "The Demon in the Dark", "Claw and Order", "Borderlands Science!", "Sanctuary",
        "Just A Prick", "The Kevin Konundrum", "Cistern of Slaughter",
        "The Slaughter Shaft", "Slaughterstar 3000", "Welcome to Slaughterstar 3000",
        "Kill Captain Thunk and Sloth", "Discover the Trial of Cunning",
        "Discover the Trial of Discipline", "Discover the Trial of Fervor",
        "Discover the Trial of Instinct", "Discover the Trial of Supremacy",
        "Discover the Trial of Survival", "Trial of Cunning", "Trial of Discipline",
        "Trial of Fervor", "Trial of Instinct", "Trial of Supremacy", "Trial of Survival",
    ],
}


def _by_area(groups: Dict[str, List[str]]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for area, names in groups.items():
        for name in names:
            result.setdefault(name, area)
    return result


KILL_AREAS = _by_area(_KILL_GROUPS)
MISSION_AREAS = _by_area(_MISSION_GROUPS)


# Areas with no access item. Covenant Pass is the start. The two limited-time
# event maps are always open in the game menu, so their checks must not hold keys.
UNLOCKED_AREAS = {COVENANT_PASS, "The Heck Hole", "Villa Ultraviolet"}

# Story parent of each map. A map region connects from its parent region, so a
# key cannot open a map you cannot reach yet and the seed follows the story.
# The DLC hub is a child of the base-game hub. Every DLC group is a child of the
# DLC hub, so all DLC maps stay together and apart from the base-game maps.
AREA_PARENTS: Dict[str, str] = {
    DLC_HUB: THE_DROUGHTS,
    "Handsome Jackpot": DLC_HUB,
    "Guns, Love, and Tentacles": DLC_HUB,
    "Bounty of Blood": DLC_HUB,
    "Psycho Krieg": DLC_HUB,
    "Designer's Cut": DLC_HUB,
    "Director's Cut": DLC_HUB,
    "The Droughts": "Covenant Pass",
    "Ascension Bluff": "The Droughts",
    "Devil's Razor": "The Droughts",
    "Meridian Outskirts": "The Droughts",
    "Meridian Metroplex": "Meridian Outskirts",
    "Lectra City": "Meridian Metroplex",
    "Skywell-27": "Meridian Metroplex",
    "Atlas HQ": "Skywell-27",
    "Athenas": "Meridian Metroplex",
    "Forgotten Basilica": "Meridian Metroplex",
    "Floodmoor Basin": "Forgotten Basilica",
    "The Anvil": "Floodmoor Basin",
    "Jakobs Estate": "Floodmoor Basin",
    "Voracious Canopy": "Floodmoor Basin",
    "Ambermire": "Floodmoor Basin",
    "Blackbarrel Cellars": "Floodmoor Basin",
    "Floating Tomb": "Blackbarrel Cellars",
    "Splinterlands": "Floating Tomb",
    "Carnivora": "Splinterlands",
    "Guts of Carnivora": "Carnivora",
    "Cathedral of the Twin Gods": "Carnivora",
    "The Great Vault": "Cathedral of the Twin Gods",
    "Desolation's Edge": "The Great Vault",
    "Tazendeer Ruins": "Desolation's Edge",
    "Pyre of Stars": "Desolation's Edge",
    "Destroyer's Rift": "Pyre of Stars",
    "Spendopticon": "Handsome Jackpot",
    "Impound Deluxe": "Spendopticon",
    "Compactor": "Impound Deluxe",
    "Jack's Secret": "Compactor",
    "VIP Tower": "Jack's Secret",
    "Skittermaw Basin": "Guns, Love, and Tentacles",
    "Cursehaven": "Skittermaw Basin",
    "Dustbound Archives": "Cursehaven",
    "Cankerwood": "Skittermaw Basin",
    "Negul Neshai": "Cankerwood",
    "Heart's Desire": "Negul Neshai",
    "Blastplains": "Bounty of Blood",
    "Ashfall Peaks": "Blastplains",
    "Obsidian Forest": "Ashfall Peaks",
    "Bloodsun Canyon": "Obsidian Forest",
    "Crater's Edge": "Bloodsun Canyon",
    "Castle Crimson": "Psycho Krieg",
    "Sapphire Run": "Castle Crimson",
    "Benediction of Pain": "Sapphire Run",
    "Vaulthalla": "Benediction of Pain",
    "Eschaton Row": "Director's Cut",
    "Enoch's Grove": "Eschaton Row",
    "Karass Canyon": "Enoch's Grove",
    "Scryer's Crypt": "Karass Canyon",
    "Stormblind Complex": "Designer's Cut",
    "Darkthirst Dominion": "Director's Cut",
    "Midnight Cairn": "The Droughts",
    "Minos Prime": "The Droughts",
    "The Heck Hole": "The Droughts",
    "Villa Ultraviolet": "The Droughts",
}


def area_item_name(area: str) -> str:
    return f"{area} Access"


def _build(base: int, category: str, entries: List[tuple],
           areas: Dict[str, str], dlc: bool = False) -> Dict[str, LocData]:
    # entries: (AP display name, in-game name). The map comes from `areas`.
    # A check on a DLC map is a DLC check, so `dlc_checks` turns all DLC
    # content off together: kills, missions and the DLC map keys.
    result: Dict[str, LocData] = {}
    for i, entry in enumerate(entries):
        name, game_name = entry[0], entry[1]
        area = areas.get(name, WORLD)
        result[name] = LocData(base + i, game_name, area, category,
                               dlc or area in AREA_DLC)
    return result

kill_checks = _build(KILL_BASE, "kill", [
    ("Boss: Shiv", "Kill: Shiv"),
    ("Boss: Mouthpiece", "Kill: Mouthpiece"),
    ("Boss: Captain Traunt", "Kill: Captain Traunt"),
    ("Boss: Katagawa-Ball", "Kill: Katagawa Ball"),
    ("Boss: Gigamind", "Kill: Gigamind"),
    ("Boss: Katagawa Jr.", "Kill: Katagawa Jr."),
    ("Boss: The Rampager", "Kill: The Rampager"),
    ("Boss: GenIVIV", "Kill: GenIVIV"),
    ("Hunt: Skrakk", "Kill: Skrakk"),
    ("Unique: Under Taker", "Kill: Under Taker"),
    ("Unique: Truffllemunch", "Kill: Truffllemunch"),
    ("Unique: Buttmunch", "Kill: Buttmunch"),
    ("Unique: Mincemeat", "Kill: Mincemeat"),
    ("Unique: The Holy Dumptruck", "Kill: The Holy Dumptruck"),
    ("Unique: Demoskaggon", "Kill: Demoskaggon"),
    ("Hunt: Lavender Crawly", "Kill: Lavender Crawly"),
    ("Unique: Max", "Kill: Max"),
    ("Unique: Rax", "Kill: Rax"),
    ("Unique: Borman Nates", "Kill: Borman Nates"),
    ("Unique: Archer Rowe", "Kill: Archer Rowe"),
    ("Assassination: Baron Noggin", "Kill: Baron Noggin"),
    ("Hunt: Chupacabratch", "Kill: Chupacabratch"),
    ("Unique: Private Beans", "Kill: Private Beans"),
    ("Unique: Tumorhead", "Kill: Tumorhead"),
    ("Assassination: Judge Hightower", "Kill: Judge Hightower"),
    ("Unique: Urist McEnforcer", "Kill: Urist McEnforcer"),
    ("Unique: One Punch", "Kill: One Punch"),
    ("Unique: Wick", "Kill: Wick"),
    ("Unique: Warty", "Kill: Warty"),
    ("Boss: Killavolt", "Kill: Killavolt"),
    ("Assassination: Handsome Jackie", "Kill: Handsome Jackie"),
    ("Unique: Dinklebot", "Kill: Dinklebot"),
    ("Unique: Red Power Trooper", "Kill: Red Power Trooper"),
    ("Unique: Black Power Trooper", "Kill: Black Power Trooper"),
    ("Unique: Yellow Power Trooper", "Kill: Yellow Power Trooper"),
    ("Unique: Blue Power Trooper", "Kill: Blue Power Trooper"),
    ("Unique: Turnkey Tim", "Kill: Turnkey Tim"),
    ("Hunt: Indo Tyrant", "Kill: Indo Tyrant"),
    ("Unique: Artemis", "Kill: Artemis"),
    ("Unique: Muldock the Anointed", "Kill: Muldock the Anointed"),
    ("Hunt: Chonk Stomp", "Kill: Chonk Stomp"),
    ("Unique: Anointed X-4", "Kill: Anointed X-4"),
    ("Unique: Anointed X-2", "Kill: Anointed X-2"),
    ("Unique: Anointed X-3", "Kill: Anointed X-3"),
    ("Assassination: Mother of Grogans", "Kill: Mother of Grogans"),
    ("Assassination: Sky Bullies", "Kill: Sky Bullies"),
    ("Unique: Anointed Alpha", "Kill: Anointed Alpha"),
    ("Boss: Warden", "Kill: Warden"),
    ("Unique: Azalea", "Kill: Azalea"),
    ("Unique: El Dragon Jr.", "Kill: El Dragon Jr."),
    ("Boss: Billy the Anointed", "Kill: Billy the Anointed"),
    ("Assassination: Heckle & Hyde", "Kill: Heckle & Hyde"),
    ("Unique: King Bobo the Almighty", "Kill: King Bobo the Almighty"),
    ("Unique: Maxitrillion", "Kill: Maxitrillion"),
    ("Hunt: Jabbermogwai", "Kill: Jabbermogwai"),
    ("Unique: Red Jabber", "Kill: Red Jabber"),
    ("Unique: King Gnasher", "Kill: King Gnasher"),
    ("Assassination: Psycho Billies", "Kill: Psycho Billies"),
    ("Unique: The Unstoppable", "Kill: The Unstoppable"),
    ("Boss: Aurelia", "Kill: Aurelia"),
    ("Boss: Graveward", "Kill: Graveward"),
    ("Unique: Sheega", "Kill: Sheega"),
    ("Unique: Rohner", "Kill: Rohner"),
    ("Hunt: Antalope", "Kill: Antalope"),
    ("Assassination: Hot Karl", "Kill: Hot Karl"),
    ("Unique: Big Donny", "Kill: Big Donny"),
    ("Unique: The Big-D", "Kill: The Big-D"),
    ("Unique: Vermilingua", "Kill: Vermilingua"),
    ("Unique: Queen Ant Wanette", "Kill: Queen Ant Wanette"),
    ("Hunt: Pheonix", "Kill: Pheonix"),
    ("Assassination: DJ Deadsk4g", "Kill: DJ Deadsk4g"),
    ("Unique: Princess Tarantella ll", "Kill: Princess Tarantella ll"),
    ("Unique: Road Dog", "Kill: Road Dog"),
    ("Unique: I'm Rakkman", "Kill: I'm Rakkman"),
    ("Unique: The Tink Train", "Kill: The Tink Train"),
    ("Boss: Agonizer 9000", "Kill: Agonizer 9000"),
    ("Unique: Rachel the Anointed", "Kill: Rachel the Anointed"),
    ("Assassination: Crushjaw", "Kill: Crushjaw"),
    ("Boss: Troy Calypso", "Kill: Troy Calypso"),
    ("Hunt: Blinding Banshee", "Kill: Blinding Banshee"),
    ("Boss: General Traunt", "Kill: General Traunt"),
    ("Unique: Lt. Preston", "Kill: Lt. Preston"),
    ("Assassination: Atomic", "Kill: Atomic"),
    ("Assassination: Sylestro", "Kill: Sylestro"),
    ("Hunt: Brood Mother", "Kill: Brood Mother"),
    ("Boss: Tyreen the Destroyer", "Kill: Tyreen the Destroyer"),
    ("Killer: Junpai Goat Eater", "Kill: Junpai Goat Eater"),
    ("Killer: Evil Saint Lawrence", "Kill: Evil Saint Lawrence"),
    ("Killer: DEGEN-3", "Kill: DEGEN-3"),
    ("Killer: Gorgeous Armada", "Kill: Gorgeous Armada"),
    ("Boss: Scraptrap Prime", "Kill: Scraptrap Prime"),
    ("Boss: Fabricator Mk II", "Kill: Fabricator Mk II"),
    ("Killer: Loco Chantelle", "Kill: Loco Chantelle"),
    ("Boss: Freddie the Traitor", "Kill: Freddie the Traitor"),
    ("Boss: Jackpot", "Kill: Jackpot"),
    ("Unique: DJ Spinsmouth", "Kill: DJ Spinsmouth"),
    ("Hunt: Yeti", "Kill: Yeti"),
    ("Boss: Eista", "Kill: Eista"),
    ("Unique: Vincent", "Kill: Vincent"),
    ("Unique: Amach", "Kill: Amach"),
    ("Hunt: Kritchy", "Kill: Kritchy"),
    ("Boss: Empowered Scholar", "Kill: Empowered Scholar"),
    ("Unique: Fungal Gorger", "Kill: Fungal Gorger"),
    ("Hunt: Gmork", "Kill: Gmork"),
    ("Boss: Wendigo", "Kill: Wendigo"),
    ("Unique: Shiverous the Unscathed", "Kill: Shiverous the Unscathed"),
    ("Unique: Voltborn", "Kill: Voltborn"),
    ("Hunt: Kukuwajack", "Kill: Kukuwajack"),
    ("Boss: Empowered Grawn", "Kill: Empowered Grawn"),
    ("Hunt: Kratch", "Kill: Kratch"),
    ("Unique: Tom", "Kill: Tom"),
    ("Unique: Xam", "Kill: Xam"),
    ("Boss: Eleanor and the Heart", "Kill: Eleanor and the Heart"),
    ("Hunt: Slithermaw", "Kill: Slithermaw"),
    ("Bounty: Adelai Bronson", "Kill: Adelai Bronson"),
    ("Bounty: Cal Bronson", "Kill: Cal Bronson"),
    ("Bounty: Degan Bronson", "Kill: Degan Bronson"),
    ("Bounty: Kender Bronson", "Kill: Kender Bronson"),
    ("Hunt: Vorducken", "Kill: Vorducken"),
    ("Bounty: Wrendon Esk", "Kill: Wrendon Esk"),
    ("Hunt: Ipswitch Dunne", "Kill: Ipswitch Dunne"),
    ("Hunt: Pterodomini", "Kill: Pterodomini"),
    ("Bounty: Haddon Mar", "Kill: Haddon Mar"),
    ("Bounty: Lani Dixon", "Kill: Lani Dixon"),
    ("Bounty: Garriden Loch", "Kill: Garriden Loch"),
    ("Hunt: Abbadoxis", "Kill: Abbadoxis"),
    ("Boss: Kormash", "Kill: Kormash"),
    ("Hunt: Hydragoian", "Kill: Hydragoian"),
    ("Bounty: Waylon Hurd", "Kill: Waylon Hurd"),
    ("Hunt: Lectrikor", "Kill: Lectrikor"),
    ("Hunt: Lasodactyl", "Kill: Lasodactyl"),
    ("Boss: Bellik Primis", "Kill: Bellik Primis"),
    ("Bounty: Jerrick Logan", "Kill: Jerrick Logan"),
    ("Hunt: Minosaur", "Kill: Minosaur"),
    ("Bounty: Dickon Goyle", "Kill: Dickon Goyle"),
    ("Bounty: Caber Dowd", "Kill: Caber Dowd"),
    ("Boss: Quartermaster", "Kill: Quartermaster"),
    ("Boss: Butcher Rose", "Kill: Butcher Rose"),
    ("Boss: Ruiner", "Kill: Ruiner"),
    ("Unique: Spongeboss Bulletpants", "Kill: Spongeboss Bulletpants"),
    ("Boss: Evil Mordecai", "Kill: Evil Mordecai"),
    ("Boss: Evil Brick", "Kill: Evil Brick"),
    ("Boss: Evil Lilith", "Kill: Evil Lilith"),
    ("Unique: Blackheart King", "Kill: Blackheart King"),
    ("Boss: Locomobius", "Kill: Locomobius"),
    ("Unique: Wardwatcher Alpha", "Kill: Wardwatcher Alpha"),
    ("Unique: Wardwatcher Beta", "Kill: Wardwatcher Beta"),
    ("Boss: Dr. Benedict", "Kill: Dr. Benedict"),
    ("Boss: Psychoreaver", "Kill: Psychoreaver"),
    ("Unique: Sumo", "Kill: Sumo"),
    ("Unique: Gravekeeper", "Kill: Gravekeeper"),
    ("Unique: Beef Plissken", "Kill: Beef Plissken"),
    ("Boss: The Seer", "Kill: The Seer"),
    ("Boss: Heavyweight Harker", "Kill: Heavyweight Harker"),
    ("Raid: Hemovorous the Invincible", "Kill: Hemovorous the Invincible"),
    ("Raid: Valkyrie Squad", "Kill: Valkyrie Squad"),
    ("Raid: Wotan the Invincible", "Kill: Wotan the Invincible"),
    ("Raid: Anathema", "Kill: Anathema"),
    ("Raid: Scourage the Invincible", "Kill: Scourage the Invincible"),
    ("Event: Captain Haunt", "Kill: Captain Haunt"),
    ("Event: Tyrone Smallums", "Kill: Tyrone Smallums"),
    ("Event: FISH SLAP!!!", "Kill: FISH SLAP!!!"),
    ("Event: The Tenderizer", "Kill: The Tenderizer"),
    ("Event: Roaster", "Kill: Roaster"),
    ("Event: Franco Firewall", "Kill: Franco Firewall"),
    ("Event: Josie Byte", "Kill: Josie Byte"),
    ("Event: Joey Ultraviolet", "Kill: Joey Ultraviolet"),
], KILL_AREAS)

main_missions = _build(MAIN_MISSION_BASE, "mission_main", [
    ("Angels and Speed Demons", "Mission_Ep19_MinerDetails"),
    ("Atlas, At Last", "MIssion_Ep09_AtlasHQ"),
    ("Beneath the Meridian", "Mission_Ep10_CityVault"),
    ("Blood Drive", "Mission_Ep17_BigChase"),
    ("Children of the Vault", "Mission_Ep01_ChildrenOfTheVault"),
    ("Cold as the Grave", "Mission_Ep16_SiblingRivalry"),
    ("Cult Following", "Mission_Ep03_GetVaultMap"),
    ("Divine Retribution", "Mission_Ep23_TyreenFinalBoss"),
    ("Footsteps of Giants", "Mission_Ep21_Beachhead"),
    ("From the Ground Up", "Mission_Ep02_Sacrifice"),
    ("Going Rogue", "Mission_Ep15_MarshFields"),
    ("Hammerlocked", "Mission_Ep11_PrisonBreak"),
    ("Hostile Takeover", "Mission_Ep05_OvercomeHQBlockade"),
    ("In the Shadow of Starlight", "Mission_Ep22_TheMachine"),
    ("Lair of the Harpy", "Mission_Ep12_GrandTour"),
    ("Sanctuary", "Mission_Ep05_Sanctuary"),
    ("Space-Laser Tag", "Mission_Ep08_OrbitalPlatform"),
    ("Taking Flight", "Mission_Ep04_EarnSpaceship"),
    ("The Family Jewel", "Mission_Ep13_Watership"),
    ("The First Vault Hunter", "Mission_Ep20_FirstVaultHunter"),
    ("The Great Vault", "Mission_Ep16_DesertVault"),
    ("The Guns of Reliance", "Mission_Ep13_JakobsRebellion"),
    ("The Impending Storm", "Mission_Ep06_MeetMaya"),
], MISSION_AREAS)

side_missions = _build(SIDE_MISSION_BASE, "mission_side", [
    ("Baby Dancer", "Mission_BabyDancer"),
    ("Bad Reception", "Mission_BadReception"),
    ("Bad Vibrations", "Mission_BoneDeep"),
    ("Boom Boom Boomtown", "Mission_ItsComplicated"),
    ("Buff Film Buff", "Mission_BuffFilmBuff"),
    ("Cannonization", "Mission_Canonization"),
    ("Capture the Frag", "Mission_SpecialDelivery"),
    ("Childhood's End", "Mission_GrowingPains"),
    ("Cistern of Slaughter", "Mission_CreatureSlaughter"),
    ("Discover the Trial of Cunning", "Mission_ProvingGroundsDiscovery_Mission05"),
    ("Discover the Trial of Discipline", "Mission_ProvingGroundsDiscovery_Mission07"),
    ("Discover the Trial of Fervor", "Mission_ProvingGroundsDiscovery_Mission04"),
    ("Discover the Trial of Instinct", "Mission_ProvingGroundsDiscovery_Mission08"),
    ("Discover the Trial of Supremacy", "Mission_ProvingGroundsDiscovery_Mission06"),
    ("Discover the Trial of Survival", "Mission_ProvingGroundsDiscovery_Mission01"),
    ("Don't Truck with Eden-6", "Mission_TortureTruck"),
    ("Dump on Dumptruck", "Mission_Scoopers_Bully"),
    ("Dynasty Dash: Devil's Razor", "Mission_DynastyDash_Desert_Repeatable"),
    ("Dynasty Dash: Eden-6", "Mission_DynastyDash_Wetlands"),
    ("Dynasty Dash: Floodmoor Basin", "Mission_DynastyDash_Wetlands_Repeatable"),
    ("Dynasty Dash: Pandora", "Mission_DynastyDash_Desert"),
    ("Dynasty Diner", "Mission_DynastyDiner"),
    ("ECHOnet Neutrality", "Mission_EchoNetNeutrality"),
    ("Fire in the Sky", "Mission_BetterTimes"),
    ("Get Quick, Slick", "Mission_DriveAwayThePain"),
    ("Golden Calves", "Mission_GoldenCalves"),
    ("Head Case", "Mission_HeadCase"),
    ("Healers and Dealers", "Mission_BitterPillToSwallow"),
    ("Holy Spirits", "Mission_MonkMission"),
    ("Homeopathological", "Mission_Homeopathological"),
    ("Invasion of Privacy", "Mission_InvasionOfPrivacy"),
    ("Irregular Customers", "Mission_TheHangover"),
    ("It's Alive", "Mission_ItsAlive2"),
    ("Just A Prick", "Mission_JustAPrick"),
    ("Just Desserts", "Mission_Just_Desserts"),
    ("Kill Borman Nates", "Mission_Async_BormanNates"),
    ("Kill Captain Thunk and Sloth", "Mission_Async_CaptainThunkAndSloth"),
    ("Kill Demoskaggon", "Mission_Async_DemoSkag"),
    ("Kill Dinklebot", "Mission_Async_Dinklebot"),
    ("Kill El Dragón Jr", "Mission_Async_ElDragonJr"),
    ("Kill IndoTyrant", "Mission_Async_IndoTyrant"),
    ("Kill Killavolt", "Mission_KillKillavolt"),
    ("Kill Maxitrillion", "Mission_Async_Maxitrillion"),
    ("Kill Rakkman", "Mission_Async_Rakkman"),
    ("Kill Red Jabber", "Mission_Async_RedJabber"),
    ("Kill Road Dog", "Mission_Async_RoadDog"),
    ("Kill Tarantella", "Mission_Async_Tarantella"),
    ("Kill the Grogans and Their Mother", "Mission_Async_ThreeDragons"),
    ("Kill the Power Troopers", "Mission_Async_PowerTroopers"),
    ("Kill The Unstoppable", "Mission_Async_TheUnstoppable"),
    ("Kill Urist McEnforcer", "Mission_Async_EnforcerUrist"),
    ("Kill Wick and Warty", "Mission_Async_VicAndWarty"),
    ("Let's Get It Vaughn", "Mission_Gameshow"),
    ("Life of the Party", "Mission_BirthdaySurprise"),
    ("Malevolent Practice", "Mission_MalevolentPractice"),
    ("Maliwannabees", "Mission_PissingContest"),
    ("On the Blood Path", "Mission_FreeHugs"),
    ("Opposition Research", "Mission_OppResearch"),
    ("Pandora's Next Top Mouthpiece", "Mission_PandorasNextTopMouthpiece"),
    ("Porta Prison", "Mission_Porta-Prison"),
    ("Powerful Connections", "Mission_VendingMachineRepair"),
    ("Proof of Wife", "Mission_LastKatagawa"),
    ("Raid on Maliwan", "Mission_RaidOnMaliwan"),
    ("Raiders of the Lost Rock", "Mission_RockOnPandora"),
    ("Ratch'd Up", "Mission_RatchetItUp"),
    ("Rise and Grind", "Mission_RiseAndGrind"),
    ("Rumble In The Jungle", "Mission_RumbleJungle"),
    ("Sacked", "Mission_AureliasSkeletons"),
    ("Sell Out", "Mission_SuckerPunch"),
    ("Sheega's All That", "Mission_ChangeOfHeart"),
    ("Skag Dog Days", "Mission_FineDining"),
    ("Slaughterstar 3000", "Mission_TechSlaughter1"),
    ("Swamp Bro", "Mission_DudeBro"),
    ("Technical NOGout", "Mission_WizardOfNogs"),
    ("The Demon in the Dark", "Mission_BridgeInTheDark"),
    ("The Feeble and the Furious", "Mission_CaringForElderly"),
    ("The Homestead", "Mission_Homestead_Part1"),
    ("The Homestead (Part 2)", "Mission_Homestead_Part2"),
    ("The Homestead (Part 3)", "Mission_Homestead_Part3"),
    ("The Kevin Konundrum", "Mission_Infestation"),
    ("The Slaughter Shaft", "Mission_COVSlaughter1"),
    ("Transaction-Packed", "Mission_DestroyerOfWorlds"),
    ("Trial of Cunning", "Mission_ProvingGrounds_Mission05"),
    ("Trial of Discipline", "Mission_ProvingGrounds_Mission07"),
    ("Trial of Fervor", "Mission_ProvingGrounds_Mission04"),
    ("Trial of Instinct", "Mission_ProvingGrounds_Mission08"),
    ("Trial of Supremacy", "Mission_ProvingGrounds_Mission06"),
    ("Trial of Survival", "Mission_ProvingGrounds_Mission01"),
    ("Under Taker", "Mission_UnderwearTink"),
    ("Welcome to Slaughterstar 3000", "Mission_TechSlaughterDiscovery"),
    ("Wildlife Conservation", "Mission_WildlifeConservation"),
    ("Witch's Brew", "Mission_WitchesBrew"),
], MISSION_AREAS)

dlc_main_missions = _build(DLC_MAIN_MISSION_BASE, "mission_main", [
    ("Enter the Psychoscape", "ALI_EP01"),
    ("Inhuman Trials", "ALI_EP04"),
    ("Locus of Rage", "ALI_EP05"),
    ("Siege of Castle Crimson", "ALI_EP02"),
    ("What Love Remains", "ALI_EP03"),
    ("All Bets Off", "Mission_DLC1_Ep07_TheHeist"),
    ("Jack's Wild", "Mission_DLC1_Ep06_TheCore"),
    ("One Man's Treasure", "Mission_DLC1_Ep04_Trashtown"),
    ("Playing with Fire", "Mission_DLC1_Ep02_MeetCrad"),
    ("The Handsome Jackpot", "Mission_DLC1_Ep01_MeetTimothy"),
    ("The Plan", "Mission_DLC1_Ep05_ThePlan"),
    ("Winners and Losers", "Mission_DLC1_Ep03_Impound"),
    ("Blood From A Stone", "Mission_Ep01_WestlandWelcome"),
    ("Off the Rails", "Mission_Ep03_ObsidianForest"),
    ("Riding to Ruin", "Mission_Ep05_Crater"),
    ("The Name of the Law", "Mission_Ep02_Bathhouse"),
    ("Where It All Started", "Mission_Ep04_Facility"),
    ("On the Mountain of Mayhem", "EP05_DLC2"),
    ("The Call of Gythian", "EP06_DLC2"),
    ("The Case of Wainwright Jakobs", "EP03_DLC2"),
    ("The Horror in the Woods", "EP04_DLC2"),
    ("The Party Out of Space", "EP01_DLC2"),
    ("The Shadow Over Cursehaven", "EP02_DLC2"),
], MISSION_AREAS, dlc=True)

dlc_side_missions = _build(DLC_SIDE_MISSION_BASE, "mission_side", [
    ("A Good Egg", "ALI_SM_AllShapesAndCalibers"),
    ("Blast Requests", "ALI_SM_BlastRequests"),
    ("Brainstorm", "ALI_SM_WhenItRains"),
    ("Check, Please", "ALI_SM_ChecksAndBalances"),
    ("Does a Body Good", "ALI_SM_StrongBones"),
    ("Don't Call it a Rorschach", "ALI_SM_InkBlots"),
    ("Hot and Unbothered", "ALI_SM_HotNBothered"),
    ("It's an Allegory", "ALI_SM_ShadesOfTruth"),
    ("Krieg's on Parade", "ALI_SM_ParadeHarpoon"),
    ("Laid to Rust", "ALI_SM_GoodbyeOldFriend"),
    ("Remodel Behavior", "ALI_SM_ExposureTherapy"),
    ("Scratch, Don't Sniff", "ALI_SM_SpineTingler"),
    ("That Rings a Something", "ALI_SM_ThatRingsABell"),
    ("Acid Trip", "Mission_DLC1_Side_AcidTrip"),
    ("Do it for Digby - Part 1", "Mission_DLC1_Side_DoItForDigby_Part1"),
    ("Do it for Digby - Part 2", "Mission_DLC1_Side_DoItForDigby_Part2"),
    ("Do it for Digby - Part 3", "Mission_DLC1_Side_DoItForDigby_Part3"),
    ("Double Down", "Mission_DLC1_Side_DoubleDown"),
    ("Heart of Gold", "Mission_DLC1_Side_HeartOfGold"),
    ("Raging Bot", "Mission_DLC1_Side_RagingBot"),
    ("Regaining One's Feet", "Mission_DLC1_Side_RegainingOnesFeet"),
    ("Sisterly Love", "Mission_DLC1_Side_BrotherlyLove"),
    ("The Great Escape", "Mission_DLC1_Side_GreatEscape"),
    ("Too Much Of A Good Thing", "Mission_DLC1_Side_TooMuchOfAGoodThing"),
    ("Devil Rustlers", "Mission_RustlerBaby"),
    ("Dirty Deeds", "Mission_DirtyDeeds"),
    ("Lost and Found", "Mission_AnimalControl"),
    ("Miracle Elixir Fixer", "Mission_SnakeOil"),
    ("Money Back Guarantee", "Mission_MoneyBackGuarantee"),
    ("Of Blood and Beans", "Mission_BloodAndBeans"),
    ("Saurdew Valley", "Mission_SaurdewValley"),
    ("The Dandy and Damsel", "Mission_LoveBarsNone"),
    ("The Legend of McSmugger", "Mission_TheLegendOfMcSmugger"),
    ("The Meatman Prophecy", "Mission_GhostStories"),
    ("The Quick and the Quickerer", "Mission_Dueling"),
    ("Call of the Deep", "SideMission_DLC2_WhereIBelong"),
    ("Cold Case: Buried Questions", "SideMission_DLC2_PrivateEyePart1"),
    ("Cold Case: Forgotten Answers", "SideMission_DLC2_PrivateEyePart3"),
    ("Cold Case: Restless Memories", "SideMission_DLC2_PrivateEyePart2"),
    ("Happily Ever After", "SideMission_DLC2_HappilyEverAfter"),
    ("Kill Amach", "Mission_Async_ZealotPilfer"),
    ("Kill Fungal Gorger", "Mission_Async_MushroomGiant"),
    ("Kill Shiverous the Unscathed", "Mission_Async_FrostbiteDragon"),
    ("Kill Voltborn", "Mission_Async_Shocker"),
    ("Sinister Sounds", "SideMission_DLC2_SinisterSounds"),
    ("The Great Escape (Part 2)", "SideMission_DLC2_ReturnOfMaxSky"),
    ("The Madness Beneath", "SideMission_DLC2_IntoTheDeep"),
    ("The Nibblenomicon", "SideMission_DLC2_Necrocookmicon"),
    ("The Proprietor: Empty Bottles", "SideMission_DLC2_Bounty_DebtCollector"),
    ("The Proprietor: Rare Vintage", "SideMission_DLC2_Bounty_BusinessAsUsual"),
    ("We Slass!", "SideMission_DLC2_WeSlassPart1"),
    ("We Slass! (Part 2)", "SideMission_DLC2_WeSlassPart2"),
    ("We Slass! (Part 3)", "SideMission_DLC2_WeSlassPart3"),
    ("Arms Race", "Mission_GearUp"),
    ("Arms Race: Introduction", "Mission_GearUp_Intro"),
    ("Mysteriouslier: Ghosts of Karass Canyon", "Mission_Ixora_Main03"),
    ("Mysteriouslier: Horror at Scryer's Crypt", "Mission_Ixora_Main04"),
    ("Mysteriouslier: Murder on Eschaton Row", "Mission_Ixora_Main01"),
    ("Mysteriouslier: The Vanishing of Hizzen Mays", "Mission_Ixora_Main02"),
    ("You. Will. Die. (Over and Over.)", "Mission_Ixora_VarkidBoss"),
    ("Discovery: Takedown at the Maliwan Blacksite", "Mission_Raid1Intro"),
    ("Takedown at the Maliwan Blacksite", "Mission_Raid1"),
    ("Discovery: Takedown at the Guardian Breach", "Mission_Takedown2_Intro"),
    ("Takedown at the Guardian Breach", "Mission_Takedown2"),
    ("Bloody Harvest: Descent into Heck", "Mission_Season_01_Intro"),
    ("Bloody Harvest: The Rebloodening", "Mission_Season_01_Repeatable"),
    ("Claw and Order", "Mission_Maurice"),
    ("Revenge of the Cartels II: The Revengening", "Mission_Season_02_Repeatable"),
    ("Revenge of the Cartels: Ultraviolet Nights", "Mission_Season_02_Intro"),
    ("Borderlands Science!", "Mission_CitizenScience_Intro"),
], MISSION_AREAS, dlc=True)

location_table: Dict[str, LocData] = {
    **kill_checks,
    **main_missions,
    **side_missions,
    **dlc_main_missions,
    **dlc_side_missions,
}

def _check_area_tables() -> None:
    """Warn when a map table drifts from the check list or the story tree."""
    mission_table = {
        **main_missions, **side_missions, **dlc_main_missions, **dlc_side_missions,
    }
    problems: List[str] = []
    for label, names, areas in (("kill", kill_checks, KILL_AREAS),
                                ("mission", mission_table, MISSION_AREAS)):
        unknown = sorted({area for area in areas.values() if area not in AREAS and area != WORLD})
        if unknown:
            problems.append(f"{label} map table names unknown areas {unknown}")
        typo = sorted(set(areas) - set(names))
        if typo:
            problems.append(f"{label} map table names checks that do not exist {typo}")
    filed = sum(len(names) for groups in (_KILL_GROUPS, _MISSION_GROUPS)
                for names in groups.values())
    if filed != len(KILL_AREAS) + len(MISSION_AREAS):
        problems.append("a check is filed under two areas")
    no_parent = sorted(area for area in AREAS
                       if area != COVENANT_PASS and area not in AREA_PARENTS)
    if no_parent:
        problems.append(f"areas with no story parent {no_parent}")
    dlc_maps = [area for maps in DLC_GROUPS.values() for area in maps]
    if sorted(dlc_maps) != sorted(AREA_DLC):
        problems.append("a map is in two DLC groups")
    unknown_dlc = sorted(set(dlc_maps) - set(AREAS))
    if unknown_dlc:
        problems.append(f"DLC groups name unknown areas {unknown_dlc}")
    wrong_parent: List[str] = []
    for group, maps in DLC_GROUPS.items():
        if AREA_PARENTS.get(maps[0]) != group:
            wrong_parent.append(maps[0])
        wrong_parent.extend(area for area in maps[1:]
                            if AREA_PARENTS.get(area) != group
                            and AREA_DLC.get(AREA_PARENTS.get(area, "")) != group)
    if wrong_parent:
        problems.append(f"DLC maps not under their DLC group {wrong_parent}")
    if problems:
        # A warning, not an error: one bad map name must not stop every world
        # from loading when Archipelago starts.
        logging.warning("Borderlands 3: " + "; ".join(problems))


_check_area_tables()

# Fallback goal when the player leaves `goal` empty.
DEFAULT_GOAL = "Taking Flight"


def get_location_names() -> Dict[str, int]:
    return {name: data.ap_code for name, data in location_table.items()}


def get_game_name_to_id() -> Dict[str, int]:
    # What the mod needs: in-game identifier -> AP location id
    return {data.game_name: data.ap_code for data in location_table.values()}


def is_valid_location(world: "Borderlands3World", name: str) -> bool:
    if name in world.goal_locations:
        return True
    from .options import MissionChecks

    data = location_table[name]
    if data.dlc and not world.options.dlc_checks.value:
        return False
    if data.category == "kill":
        return bool(world.options.kill_checks.value)
    if data.category == "mission_main":
        mode = world.options.mission_checks.value
        return mode in (MissionChecks.option_main_only, MissionChecks.option_all)
    if data.category == "mission_side":
        mode = world.options.mission_checks.value
        return mode in (MissionChecks.option_side_only, MissionChecks.option_all)
    return False


def region_has_checks(world: "Borderlands3World", region: str) -> bool:
    return any(data.region == region and is_valid_location(world, name)
               for name, data in location_table.items())


def dlc_groups_with_checks(world: "Borderlands3World") -> List[str]:
    """DLC branches that hold at least one enabled check, in DLC_GROUPS order."""
    return [group for group, maps in DLC_GROUPS.items()
            if any(region_has_checks(world, area) for area in maps)]


def areas_with_checks(world: "Borderlands3World") -> List[str]:
    """Areas that hold at least one enabled check, in AREAS order."""
    return [area for area in AREAS if region_has_checks(world, area)]


def get_total_locations(world: "Borderlands3World") -> int:
    return sum(1 for name in location_table if is_valid_location(world, name))
