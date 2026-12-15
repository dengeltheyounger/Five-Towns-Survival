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
START_PEOPLE = (8, 11)        # each town starts with a random number of people in this range (was 4-6 until 2026-12-14)
START_CHILDREN = (1, 3)       # of them, children aged 3-14 (unrelated to anyone, like everyone who woke here)
START_YOUNG = 2               # at least this many women and this many men aged 17-32; the other grown people are 17-45
START_STORES = {"food": (10, 20), "wood": (4, 10), "edge": (0, 3)}   # each town's starting stores, drawn at random (scaled up with the towns)
ADULT_AGE = 16 * YEAR         # fully grown; can have children
NURSING_AGE = 2 * YEAR        # until then a baby is carried and nursed by its mother and cannot act
FERTILE_MAX_AGE = 45 * YEAR
FERTILE_MIN_AGE = {"f": 13 * YEAR, "m": 14 * YEAR}   # puberty: no conception before this
EARLY_FERTILITY = 0.5         # conception chance for a girl under ADULT_AGE, relative to a grown woman
# Breastfeeding holds back the next pregnancy (2026-12-14). Conception chance for a woman nursing a baby, by the
# year of age of the youngest baby she nurses (her own or one she took up). Agents are told nothing about it.
NURSING_FERTILITY = {0: 0.1, 1: 0.35}
YOUNG_MOTHER_RISK = 2.0       # miscarriage chance and harm in childbirth are multiplied for mothers under ADULT_AGE
OLD_AGE = 55 * YEAR           # death chance starts rising
PREGNANCY_TURNS = 3
CONCEIVE_CHANCE = 0.5
ACTIONS_PER_PERSON = 2
MOVE_RANGE = 5                # tiles per move action
CHILD_MOVE_RANGE = {6: 2, 10: 3}   # under this many years: tiles per move
CHILD_FRAILTY = 1.5           # children under 10 take this much more harm from cold and sickness
CARRY_CAPACITY = 20           # load a grown person can carry; scales with the same age factor as strength
WEIGHT = {"food": 1, "seed": 1, "wood": 1, "stone": 2, "sheets": 0.1, "hide": 1, "edge": 1, "grass": 1,
          "water": 1, "waterskin": 0.5, "bucket": 1, "waste": 1, "rotted waste": 1}

# --- Toil ------------------------------------------------------------------
# weariness per season = heavy work done - FATIGUE_SUSTAINABLE (rest takes off 2 more)
FATIGUE_SUSTAINABLE = 1.5
HEAVY_WORK = {"gather": 1, "fish": 1, "farm": 1, "build": 1, "strike": 1, "restrain": 1,
              "found": 1, "repair": 1, "hunt": 1, "butcher": 0.5, "craft": 0.5, "move": 0.5,
              "tend": 0.5}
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
PACK_MAX = 2                  # animals one person can lead
HERD_WATER = 0.5              # water each kept or led animal needs a season (times its feed) where there is none to drink

# --- Waste -----------------------------------------------------------------
# Agents are told only that people and animals produce waste and that it affects its surroundings.
WASTE_ADULT = 1.0             # waste a person leaves where they are each season
WASTE_CHILD = 0.5             # under 10
WASTE_BABY = 0.25
WASTE_ANIMAL = 0.25           # each kept or led animal, times its feed (a cow leaves twice a sheep's)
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
FOOD_PER_ANIMAL = 4           # food from one hunted wild animal (plus 1 hide); kept animals give their kind's meat
# Livestock need housing and care (2026-12-14). Agents are told only that a pen shelters animals and that
# people can tend the herds, not what happens without them.
HERD_PER_PEN = 6              # animal units one standing pen shelters (a cow or horse is 2 units)
HERD_PER_TENDER = 15          # animal units one person tending for a season can herd (was 8 before grazing)
DOG_HERDING = 10              # more units a herder can handle with each dog (at most DOGS_PER_HERDER dogs each)
DOGS_PER_HERDER = 2
HERD_WINTER_LOSS = {"bountiful": 0.1, "good": 0.2, "normal": 0.3, "poor": 0.45, "harsh": 0.6}   # unsheltered, per winter, times the kind's cold
HERD_UNTENDED_SICK = 2        # herd sickness chance multiplied by this when no one tends them (in step with the share untended)

# --- Grazing (2026-12-14) ----------------------------------------------------
# Agents are told only "Animals need food and water, as people do." and that grass can be gathered (cut).
# Grass is its own tile resource, apart from people's wild food. One unit feeds one sheep for a season.
GRASS_CAP = {"plains": 10, "river": 10, "marsh": 6, "hills": 5, "forest": 2}
GRASS_GROW = {"spring": 0.7, "summer": 0.5, "autumn": 0.25, "winter": 0.0}   # share of the gap to full, times weather and soil
GRASS_SHORT = 0.3             # grass cropped below this share of full regrows more slowly (down to GRASS_SHORT_GROW of normal at bare)
GRASS_SHORT_GROW = 0.25
GRASS_RESIDUAL = 0.1          # animals cannot crop grass below this share of full (a scythe can)
GRASS_WINTER_WEATHERING = 0.25   # share of standing grass that withers away each winter
WINTER_REACH = {"bountiful": 0.8, "good": 0.6, "normal": 0.4, "poor": 0.25, "harsh": 0.1}   # share of standing grass not under snow
HERD_STORE_FOOD = 0.75        # stored food fed to an animal per unit of its feed (grain-feeding is dear)
BROWSE_WASTE = 1.5            # wild food trampled and spoiled per unit eaten, times (1 - the kind's browse)
BROWSE_MAX = 0.5              # share of a tile's wild food herds can take in a season
GATHER_GRASS = (2.0, 4.0)     # grass cut per action (a hafted edge cuts half again as much)
GRASS_SPOIL = 0.15            # cut grass kept in the open rots this share a season
GRASS_SPOIL_STORED = 0.03     # under a storage roof
HERD_STARVE = 0.5             # share of a herd's shortfall (in animals) that dies of it; the rest grow thin
HERD_THIN = 0.1               # shortfall above which a herd does not breed
HERDED_RANGE = 2              # tiles out that herders take their animals to graze and drink
ROAM_BREED = 0.7              # animals left to roam breed this much (young lost in the open)
# Herded animals stray at a share of their kind's roaming rate. Herders bring most strays back, fewer when they
# have too many to watch, where the land gives cover, when the animals go hungry or thirsty, and when predators
# scatter them. A flock that gets away from its herder is partly recovered (HERDED_FLOCK_LOSS of it is lost).
HERDED_STRAY_SHARE = 0.2
HERDER_STRAIN_MIN = 0.5       # rate times (this + the share of the herders' capacity in use): 0.5 to 1.5
HERD_COVER = {"plains": 1.0, "river": 1.0, "marsh": 1.5, "hills": 1.5, "forest": 2.0}
PREDATOR_SCATTER = 1.0        # rate times (1 + this x the predator pressure where they graze)
HERDED_FLOCK_LOSS = (0.1, 0.5)   # share of a herded flock lost when it gets away
ROAMING_FLOCK_LOSS = (0.3, 1.0)  # share of a roaming flock that goes off together
HUNGRY_STRAY = 2.0            # stray chance times (1 + this x shortfall)
DRY_HOME_STRAY = 2.0          # stray chance times this when there is no water at home
CROP_DAMAGE = 0.04            # share of a field's crop eaten per roaming animal unit that can reach it (at most 0.6)
# Wildness: 1 for an animal caught in the wild, 0 for a fully tame one. Young born in captivity are tamer by the
# kind's "tame" factor; herded animals lose TAME_HANDLING of their wildness each season (for a kind whose tame is
# 0.6; less for kinds that tame poorly, such as deer).
TAME_HANDLING = 0.03
WILD_STRAY = 4.0              # stray and escape chance times (1 + this x wildness)
WILD_BREED = 0.7              # breeding times (1 - this x wildness)
WILD_HANDLING = 1.0           # a wild animal takes (1 + this x wildness) units of a herder's care
# Kinds of animal, matched by words in the name the narrator gives a herd. Anything unmatched is treated as sheep.
# feed: grass (or hay) a season. units: room in a pen and a herder's care. suits: how much of the grass on that
# terrain feeds them (and the less it suits, the more they sicken). browse: how well they live on wild food.
# breed: young per animal in spring and in summer. roam: tiles they wander from home untended. stray, escape:
# chance a season of straying while roaming, and of getting out of a pen. flock: they stray together. cold:
# winter loss without shelter, times. pack: load carried when led. tame: wildness kept by each generation.
_S = {"plains": 1.0, "river": 1.0, "marsh": 0.5, "hills": 0.9, "forest": 0.5}
ANIMAL_KINDS = {
    "cattle": {"words": ("cattle", "cow", "ox", "oxen", "bull", "calf", "calves", "aurochs", "bison", "buffalo", "yak", "kine", "heifer", "steer"),
               "feed": 2, "units": 2, "suits": {"plains": 1.0, "river": 1.0, "marsh": 0.8, "hills": 0.6, "forest": 0.4},
               "browse": 0.2, "breed": 0.1, "meat": 10, "hide": 2, "roam": 2, "stray": 0.08, "escape": 0.01,
               "flock": True, "cold": 0.7, "pack": 30, "tame": 0.7, "grazes": True},
    "horses": {"words": ("horse", "pony", "ponies", "donkey", "ass", "mule", "mare", "stallion", "foal", "onager"),
               "feed": 2, "units": 2, "suits": {"plains": 1.0, "river": 0.9, "marsh": 0.5, "hills": 0.7, "forest": 0.4},
               "browse": 0.2, "breed": 0.07, "meat": 8, "hide": 1, "roam": 3, "stray": 0.12, "escape": 0.02,
               "flock": True, "cold": 0.5, "pack": 40, "tame": 0.7, "grazes": True},
    "sheep": {"words": ("sheep", "ewe", "ram", "lamb", "mouflon", "mutton"),
              "feed": 1, "units": 1, "suits": _S, "browse": 0.3, "breed": 0.15, "meat": 3, "hide": 1, "roam": 2,
              "stray": 0.06, "escape": 0.01, "flock": True, "cold": 0.5, "pack": 10, "tame": 0.6, "grazes": True},
    "goats": {"words": ("goat", "kid", "ibex", "billy", "nanny"),
              "feed": 1, "units": 1, "suits": {"plains": 0.9, "river": 0.9, "marsh": 0.6, "hills": 1.0, "forest": 1.0},
              "browse": 0.8, "breed": 0.15, "meat": 3, "hide": 1, "roam": 2, "stray": 0.10, "escape": 0.10,
              "flock": True, "cold": 0.8, "pack": 10, "tame": 0.6, "grazes": True},
    "pigs": {"words": ("pig", "boar", "hog", "swine", "sow", "piglet", "shoat"),
             "feed": 1, "units": 1, "suits": {"plains": 0.3, "river": 0.4, "marsh": 0.6, "hills": 0.3, "forest": 0.5},
             "browse": 1.0, "breed": 0.4, "meat": 4, "hide": 1, "roam": 1, "stray": 0.05, "escape": 0.02,
             "flock": False, "cold": 1.2, "pack": 0, "tame": 0.6, "grazes": True, "eats_waste": True},
    "deer": {"words": ("deer", "stag", "hind", "doe", "fawn", "elk", "moose", "reindeer", "caribou", "roe", "hart"),
             "feed": 1, "units": 1, "suits": {"plains": 0.9, "river": 0.9, "marsh": 0.7, "hills": 0.9, "forest": 1.0},
             "browse": 0.7, "breed": 0.1, "meat": 5, "hide": 1, "roam": 3, "stray": 0.2, "escape": 0.15,
             "flock": True, "cold": 0.3, "pack": 10, "tame": 0.95, "grazes": True},
    "fowl": {"words": ("hen", "chicken", "fowl", "duck", "goose", "geese", "bird", "grouse", "pheasant", "quail", "pigeon", "dove", "poultry", "rooster", "cock"),
             "feed": 0.25, "units": 0.25, "suits": {"plains": 1.0, "river": 1.0, "marsh": 1.0, "hills": 0.8, "forest": 0.8},
             "browse": 1.0, "breed": 0.5, "meat": 0.5, "hide": 0, "roam": 0, "stray": 0.03, "escape": 0.05,
             "flock": False, "cold": 1.5, "pack": 0, "tame": 0.6, "grazes": True},
    "dogs": {"words": ("dog", "wolf", "wolves", "pup", "hound", "fox", "jackal"),
             "feed": 0.5, "units": 0, "suits": {}, "browse": 0.0, "breed": 0.2, "meat": 2, "hide": 1, "roam": 0,
             "stray": 0.01, "escape": 0.01, "flock": False, "cold": 0.5, "pack": 5, "tame": 0.6, "grazes": False},
}
# what wild game is, by terrain (for catching, and for what feral strays become)
WILD_GAME = {"plains": ("aurochs", "wild horses", "deer"), "forest": ("deer", "wild boar"),
             "hills": ("wild goats", "wild sheep"), "river": ("deer", "wildfowl", "aurochs"),
             "marsh": ("wild boar", "wildfowl")}

# --- Predators (2026-12-14) ------------------------------------------------
# A tile resource like game. They are most at home in forest and hills, follow their prey (fewer where game is
# scarce, but those left are hungrier), and attack herds and people. Agents are told nothing about them.
PREDATOR_CAP = {"forest": 1.0, "hills": 0.8, "marsh": 0.4, "plains": 0.3, "river": 0.2}
PREDATOR_REGEN = 0.2
PREDATOR_HUNGER = 2.0         # attacks times (1 + this x the share of game missing on the tile)
PREDATOR_KILL = 0.06          # share of roaming animals taken a season at full predators (before hunger)
FOWL_PREDATION = 0.05         # share of fowl small hunters take a season wherever they roam unshut
PREDATOR_GUARD = {"herded": 0.25, "penned": 0.3, "roaming": 1.0}   # attacks on a herd times this
DOG_GUARD = 0.7               # times this again for each dog per herder (at most DOGS_PER_HERDER)
PREDATOR_PERSON = 0.02        # chance a season a person on a tile full of predators is attacked (before hunger)
PREDATOR_ALONE = 2.0          # times this for someone with no one else on their tile
PREDATOR_IN_SETTLEMENT = 0.2  # times this for someone in a settlement
PREDATOR_CHILD = 2.0          # times this for a child under 10
PREDATOR_WINTER = 1.5
PREDATOR_DAMAGE = (15, 60)    # health lost in an attack (a hafted edge takes a third off)
PREDATOR_NAMES = {"forest": ("wolves", "a bear"), "hills": ("wolves", "a big cat"), "plains": ("wolves",),
                  "river": ("wolves",), "marsh": ("wolves",)}
FOREST_RETURN = 16            # seasons cleared forest land left unworked takes to become forest again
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
    "pen": {"wood": {"wood": 2}, "stone": {"stone": 4}},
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
