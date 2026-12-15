"""Tunable constants. Change these freely between runs (not mid-run)."""

# --- Map -------------------------------------------------------------------
MAP_W = 24
MAP_H = 24
NUM_TOWNS = 5
MIN_TOWN_SPACING = 7          # tiles between starting settlements
MIN_FOUNDING_DISTANCE = 3     # a new settlement must be this far from any other

# --- Time ------------------------------------------------------------------
SEASONS = ["spring", "summer", "autumn", "winter"]
YEAR = 4                      # turns per year (1 turn = 1 season)

# --- People ----------------------------------------------------------------
START_PEOPLE = (4, 6)         # each town starts with a random number of people in this range (at least one woman and one man)
START_STORES = {"food": (5, 11), "wood": (2, 6), "edge": (0, 2)}   # each town's starting stores, drawn at random
ADULT_AGE = 16 * YEAR         # fully grown; can have children
NURSING_AGE = 2 * YEAR        # until then a baby is carried and nursed by its mother and cannot act
FERTILE_MAX_AGE = 45 * YEAR
FERTILE_MIN_AGE = {"f": 13 * YEAR, "m": 14 * YEAR}   # puberty: no conception before this
EARLY_FERTILITY = 0.5         # conception chance for a girl under ADULT_AGE, relative to a grown woman
YOUNG_MOTHER_RISK = 2.0       # miscarriage chance and harm in childbirth are multiplied for mothers under ADULT_AGE
OLD_AGE = 55 * YEAR           # death chance starts rising
PREGNANCY_TURNS = 3
CONCEIVE_CHANCE = 0.5
ACTIONS_PER_PERSON = 2
MOVE_RANGE = 5                # tiles per move action
CHILD_MOVE_RANGE = {6: 2, 10: 3}   # under this many years: tiles per move
CHILD_FRAILTY = 1.5           # children under 10 take this much more harm from cold and sickness
CARRY_CAPACITY = 20           # load a grown person can carry; scales with the same age factor as strength
WEIGHT = {"food": 1, "seed": 1, "wood": 1, "stone": 2, "sheets": 0.1, "hide": 1, "edge": 1,
          "water": 1, "waterskin": 0.5, "bucket": 1, "waste": 1, "rotted waste": 1}

# --- Toil ------------------------------------------------------------------
# weariness per season = heavy work done - FATIGUE_SUSTAINABLE (rest takes off 2 more)
FATIGUE_SUSTAINABLE = 1.5
HEAVY_WORK = {"gather": 1, "fish": 1, "farm": 1, "build": 1, "strike": 1, "restrain": 1,
              "found": 1, "repair": 1, "hunt": 1, "butcher": 0.5, "craft": 0.5, "move": 0.5}
FATIGUE_MAX = 6
FATIGUE_HARM_AT = 3           # from this weariness on, health suffers each season
FATIGUE_DAMAGE = 5            # per point at or above FATIGUE_HARM_AT
FATIGUE_OUTPUT_LOSS = 0.08    # output lost per point of weariness
DECLINE_AGE = 50              # output starts to fall after this many years
ELDER_DECLINE_PER_YEAR = 0.025
ELDER_MIN_OUTPUT = 0.4

# --- Survival --------------------------------------------------------------
FOOD_PER_ADULT = 1.0          # per season
FOOD_PER_CHILD = 0.5          # from weaning until 10
CHILD_FOOD_AGE = 10 * YEAR
NURSING_FOOD = 0.25           # extra food a mother needs for each baby she nurses
STARVE_DAMAGE = 25
WINTER_WOOD_PER_PERSON = 0.5  # burned from settlement stores in winter
EXPOSURE_DAMAGE = 20          # winter without dwelling space or fuel
DWELLING_CAPACITY = 5
SPOIL_RATE = 0.25             # food lost per season without storage
SPOIL_RATE_STORED = 0.05
SICK_CHANCE = 0.03            # chance per season that a person falls ill on their own
SICK_CHANCE_WINTER = 0.07
SICK_HARDSHIP = 2.0           # onset chance is multiplied by this for anyone who went hungry or cold this season
SICK_DAMAGE = 15              # used for sickness the narrator causes (no kind given)
CARE_RELIEF = 8               # damage a season taken off by each person tending the sick one
# kinds of sickness: (share of cases, damage per season, seasons lo, hi, words the town hears)
SICKNESS = [
    (0.6, 8, 1, 2, "fell ill with a mild fever"),
    (0.3, 16, 2, 3, "fell ill with fever and weakness"),
    (0.1, 35, 3, 5, "fell gravely ill"),
]
CONTAGION = 0.08              # chance per season of catching it from each sick person on the same tile
CARE_CONTAGION = 0.15         # extra chance of catching it from each sick person one tends
IMMUNE_SEASONS = 8            # after recovering, a person cannot fall ill again for this long
NATURAL_HEAL = 10

# --- Crowding --------------------------------------------------------------
CROWD_AT = 12                 # people in one settlement before crowding breeds sickness
CROWD_SICK_PER_PERSON = 0.15  # each person over that adds this share to the chance of falling ill and of catching it
# The rest apply per person over CROWD_AT. None of the effects are named to the agents; they are told only that
# too many people in one settlement can cause problems. (Fouled water is no longer a crowding rule: waste does it.)
CROWD_WORN_REGEN = 0.06       # worn ground: regrowth lost on its tile and the tiles around it (down to 0.3 of normal)
CROWD_FIRE = 0.02             # chance each winter that fire breaks out among its wooden buildings (at most 0.5)
FIRE_SPREAD = 0.35            # chance the fire takes each other wooden building there
FIRE_STORE_LOSS = (0.3, 0.7)  # share of stored food and wood lost if a storage building burns
CROWD_SPOIL = 0.1             # stored food spoils this much faster

# --- Water -----------------------------------------------------------------
# Agents are told only that water is necessary for survival and that frozen water must be thawed.
WATER_NEED = 2.0              # water a person drinks a season
WATER_NEED_CHILD = 1.0        # from weaning until 10
NURSING_WATER = 0.5           # extra for a mother for each baby she nurses
THIRST_DAMAGE = 35            # health lost in a season with no water at all
VESSELS = {"waterskin": 4, "bucket": 6}   # water each holds; water can be carried or stored only in these
THAW_WOOD = 0.15              # wood burned to thaw each unit of frozen water
FREEZING_WEATHER = ("harsh", "poor", "normal")   # winters cold enough to freeze rivers, lakes, marshes and carried water
SPRING_CHANCE = {"hills": 0.2, "forest": 0.1, "plains": 0.05}   # land tiles with a spring (springs and wells never freeze)
DRY_HILLS = 0.5               # share of hill tiles where a well finds no water
START_WATER_WITHIN = 1        # each town starts with open water or a spring on its tile or next to it
PACK_LOAD = 20                # load each led animal carries
PACK_MAX = 2                  # animals one person can lead
HERD_WATER = 0.5              # water each kept or led animal needs a season where there is none to drink

# --- Waste -----------------------------------------------------------------
# Agents are told only that people and animals produce waste and that it affects its surroundings.
WASTE_ADULT = 1.0             # waste a person leaves where they are each season
WASTE_CHILD = 0.5             # under 10
WASTE_BABY = 0.25
WASTE_ANIMAL = 0.25           # each kept or led animal
WASTE_ROT = 0.25              # share of fresh waste on the ground that rots down each season
WASTE_ABSORB = 0.2            # share of rotted waste the soil takes in each season
SOIL_PER_WASTE = 0.03         # soil strength gained per unit of rotted waste taken in
SOIL_MAX = 1.5                # soil fed with waste can grow this strong (1.0 is natural)
SOIL_RICH_FADE = 0.05         # soil above 1.0 loses this much a year when left unplanted
FRESH_WASTE_SICK = 0.02       # per unit of fresh waste where a person lives or works, added to their chance of falling ill
FRESH_WASTE_SICK_MAX = 2.0
WASTE_RUNOFF = 0.1            # share of fresh waste beside water that washes into it each season (doubled in spring)
BANK_RUNOFF = 0.25            # share of fresh waste on a river or marsh tile (its banks) that washes into its water each season (doubled in spring)
WATER_CARRY = 0.85            # share of a river tile's foulness carried one tile downstream each season (the rest fades)
LAKE_CARRY = 0.3              # lakes pass this share on downstream
STILL_FADE = 0.3              # lakes and marshes clear this share each season
WELL_SEEP = 0.5               # a well or spring is fouled by this share of the fresh waste lying on its tile
FOUL_SICK = 0.08              # per unit of foulness in the water a person drinks, added to their chance of falling ill
FOUL_SICK_MAX = 3.0
FOUL_FISH = 0.03              # share of fish lost per unit of foulness each season (at most 0.6)
FOUL_SHOWN_AT = 2.0           # foulness at which people can see and smell it in the water

# --- Birth and early childhood ---------------------------------------------
MATERNAL_DEATH = 0.015        # chance a mother dies giving birth (times YOUNG_MOTHER_RISK, more when in poor health)
# chance per season that a young child dies of a sudden illness, by year of age (before sickness, hunger and cold)
CHILD_DEATH = {0: 0.03, 1: 0.01, 2: 0.007, 3: 0.005, 4: 0.004}
CHILD_DEATH_HARDSHIP = 2.0    # multiplied when the child, or the mother nursing it, went hungry or cold this season

# --- Kinship ---------------------------------------------------------------
# Agents are told nothing about it. A child's inbreeding is the kinship of its parents: 0.25 for a child of
# siblings or of parent and child, 0.125 of half-siblings, 0.0625 of first cousins. People who woke in the land
# are unrelated to one another.
INBREEDING_CHILD_DEATH = 6    # early-childhood death chance multiplied by 1 + this x the child's inbreeding
INBREEDING_FRAILTY = 2        # harm from sickness and cold multiplied by 1 + this x the child's inbreeding, for life

# --- Decay -----------------------------------------------------------------
WOOD_ROT = 0.05               # per season, in the open or carried
WOOD_ROT_STORED = 0.02        # with a storage building
BREAK_CHANCE = 0.05           # chance an edge breaks each time it is used
UPKEEP_WOOD = 1               # per building, taken at the end of each winter
NEGLECT_RUIN = 2              # winters without upkeep before a building falls
POSTED_WRITING_LIFE = 12      # seasons a posted writing stays readable outdoors

# --- Yields ----------------------------------------------------------------
# food per action for a healthy grown person, before hafted edge, season and weather
GATHER_FOOD = (0.7, 1.5)      # was 2-4
FISH_FOOD = (0.8, 1.8)        # was 2-5
HUNT_KILLS = 0.35             # animals killed per hunt on average, times health and edge (was about 1)
HARVEST_FOOD_PER_WORK = 2.0   # food per unit of farming work at harvest, times the land's fertility (was 4)
LAND_CAP_SCALE = {"food": 0.5, "fish": 0.5, "game": 0.5}   # wild food, fish and game a tile can hold, against the old maps

# --- Land and animals ------------------------------------------------------
HERD_SICK_CHANCE = 0.04       # chance per season that sickness goes through a herd
HERD_SICK_LOSS = (0.2, 0.6)   # share of the herd it kills
FOOD_PER_ANIMAL = 4          # food from one hunted or slaughtered animal (plus 1 hide)
HERD_FOOD_PER_ANIMAL = 0.25   # grazing (or stored food) each kept animal needs a season
HERD_BREED_RATE = 0.15        # young per animal in spring and summer, when fed
SOIL_WEAR_PER_WORK = 0.04     # fertility lost per unit of farming work harvested
SOIL_FALLOW_RECOVERY = 0.15   # fertility regained by a plot left unplanted for a year
SOIL_FLOOR = 0.2
SEED_PER_FIELD = 1            # seed used to sow a field (tending it afterwards takes none)
HARVEST_SEED_PER_WORK = 1.0   # seed returned per unit of farming work (times the land's fertility)
WILD_SEED_SHARE = 0.25        # seed gathered with wild food on grassland, as a share of the food
WILD_SEED_SEASONS = ("summer", "autumn")
SEED_SPOIL_RATE = 0.03        # per season; dry grain keeps far better than food
FEATURE_NOTE_MAX = 160        # narrator memory: one short line per lasting thing
FEATURES_SHOWN = 12           # at most this many nearby lasting things are shown per ruling

# --- Costs (wood, stone) ---------------------------------------------------
BUILD_COSTS = {   # kind -> material -> cost. Wooden buildings need yearly upkeep; stone ones do not.
    "dwelling": {"wood": {"wood": 4}, "stone": {"stone": 6, "wood": 1}},
    "storage": {"wood": {"wood": 3, "stone": 1}, "stone": {"stone": 5, "wood": 1}},
    "workshop": {"wood": {"wood": 3, "stone": 2}, "stone": {"stone": 6, "wood": 1}},
    "wall": {"wood": {"wood": 5}, "stone": {"stone": 6}},
    "well": {"wood": {"wood": 3, "stone": 1}, "stone": {"stone": 4, "wood": 1}},
    "other": {"wood": {"wood": 3}, "stone": {"stone": 4}},
}
CRAFT_COSTS = {
    "edge": {"wood": 1, "stone": 1},   # a shaped stone edge on a wooden haft: what it is for is the agents' to decide
    "sheets": {"wood": 1},          # makes SHEETS_PER_CRAFT sheets
    "waterskin": {"hide": 1},
    "bucket": {"wood": 1},
}
SHEETS_PER_CRAFT = 5
FOUND_COST = {"wood": 6, "food": 4}

# --- Chance ----------------------------------------------------------------
# The dice, not the chance agent, decide whether chance stirs in a season, and if so where and in what part of
# nature. The chance agent decides what happens there, if anything. It is not called in quiet seasons.
CHANCE_STIRS = 0.5            # share of seasons in which chance stirs
CHANCE_DOMAINS = [
    "wind and storms", "rain, drought and snow", "frost, heat and the timing of the seasons",
    "rivers, lakes and springs", "water underground", "the sea and the coast",
    "earth and rock: slopes, caves, tremors and sinkholes", "clay, flint, salt and other things in the ground",
    "the soil", "fire", "trees and forest", "grasses, seeds, fruit and wild plants", "fungi, moulds and rot",
    "insects, worms and other small creatures", "birds", "fish and other water life", "large wild animals",
    "hunting beasts", "tame animals and herds", "sickness in people", "sickness in animals and plants",
    "the sky: sun, moon, stars and lights in the night",
]

# --- LLM -------------------------------------------------------------------
AGENT_MODEL = "sonnet"
NARRATOR_MODEL = "sonnet"
AGENT_TIMEOUT = 600           # seconds per call
NOTES_MAX_CHARS = 5000        # town memory the agent rewrites each turn
WRITING_MAX_CHARS = 2000
SPEECH_MAX_CHARS = 600
