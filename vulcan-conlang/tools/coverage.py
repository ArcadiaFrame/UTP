"""Coverage audit: which everyday meanings (the UTP's shared concept list, utp/concepts/concepts.csv, tier by tier)
Vulcan has a word for, and what to do with each gap.

  python3 tools/coverage.py            writes analysis/coverage.md and prints the summary

A concept counts as covered when a dictionary word has its key, shares one of its senses ("tree", "fruit") or is
named in COVERED_BY (a different gloss for the same meaning: thou is tu). Each gap is then marked:

  add          a meaning Vulcan needs: grow it, built from older words where it can be (METHOD.md, step 6)
  vulcan-kind  an Earth creature or plant whose role Vulcan fills with its own (a riding beast, not a horse):
               add the Vulcan counterpart, named for what it is on Vulcan
  skip         Earth only (kangaroo, banana, rice, coffee) or meat (Vulcans eat no meat, canon): no word until a
               story needs one; a Federation-era loan then, not a native word

The lists below are decisions, not guesses: change them here and rerun.
"""
import collections
import csv
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONCEPTS = ROOT.parent / "utp" / "concepts" / "concepts.csv"

# a different gloss for the same meaning (concept key -> Vulcan key, why)
COVERED_BY = {
    "thou": ("tu", "tu 'you' is the singular address"),
    "male-person": ("man", "kanuh 'man'"),
    "be-alive": ("live", "shal 'live'"),
    "clothes": ("clothing", "talmilot 'clothing, garments'"),
    "animal": ("beast", "zhikzhil 'beast, animal'"),
    "dog": ("hound", "karo 'hound'; the house beast is the sehlat"),
    "cry": ("weep", "zham 'weep'"),
    "snake": ("serpent", "veiwo 'serpent'"),
    "older-sister": ("elder-sibling", "alen: Vulcan sibling words do not mark sex (design)"),
    "older-brother": ("elder-sibling", "alen: Vulcan sibling words do not mark sex (design)"),
    "grandmother": ("grandparent", "tul: Vulcan kin words above the parents do not mark sex (design)"),
    "paternal-grandfather": ("grandparent", "tul: no sex or side marked above the parents (design)"),
    "flesh": ("meat", "tivto 'meat, flesh'"),
    "wolf": ("wild-hound", "built in batch 27"),
    "mouse": ("small-burrower", "built in batch 27"),
    "upper-leg-thigh": ("thigh", "built in batch 27"),
    "creek-tidal": ("sea-stream", "built in batch 27"),
    "beehive": ("hive", "built in batch 27"),
    "turtle": ("shelled-beast", "built in batch 27"),
    "firefly": ("light-insect", "built in batch 27"),
    "flea": ("biting-insect", "built in batch 27"),
    "herdsman": ("herder", "built in batch 27"),
    "fowl": ("yard-fowl", "built in batch 27"),
    "head-louse": ("louse", "built in batch 27"),
    "body-louse": ("louse", "built in batch 27"),
    "frog": ("pool-singer", "built in batch 27"),
    "horse": ("riding-beast", "built in batch 27"),
    "bee": ("honey-insect", "built in batch 27"),
    "owl": ("night-bird", "built in batch 27"),
    "heron": ("reed-bird", "built in batch 27"),
    "lamb": ("wool-beast-young", "built in batch 27"),
    "termite": ("wood-ant", "built in batch 27"),
    "mule": ("pack-beast", "built in batch 27"),
    "crow": ("dark-bird", "built in batch 27"),
    "stallion": ("riding-beast-male", "built in batch 27"),
    "mare": ("riding-beast-female", "built in batch 27"),
    "cow": ("herd-beast", "built in batch 27"),
    "bull": ("herd-beast-male", "built in batch 27"),
    "rabbit": ("long-ear", "built in batch 27"),
    "ox": ("draught-beast", "built in batch 27"),
    "vulture": ("carrion-bird", "built in batch 27"),
    "goose": ("great-water-fowl", "built in batch 27"),
    "hare": ("sand-runner", "built in batch 27"),
    "cat": ("house-cat", "built in batch 27"),
    "fox": ("sand-hound", "built in batch 27"),
    "chicken": ("yard-fowl", "built in batch 27"),
    "sheep": ("wool-beast", "built in batch 27"),
    "ram": ("wool-beast-male", "built in batch 27"),
    "ewe": ("wool-beast-female", "built in batch 27"),
    "duck": ("water-fowl", "built in batch 27"),
    "lion": ("lematya", "built in batch 27"),
    "foal": ("riding-beast-young", "built in batch 27"),
    "calf": ("herd-beast-young", "built in batch 27"),
    "hen": ("yard-fowl-female", "built in batch 27"),
    "rooster": ("yard-fowl-male", "built in batch 27"),
    "sandfly": ("sand-insect", "built in batch 27"),
    "earlobe": ("low-ear", "built in batch 27"),
    "pubic-hair": ("groin-hair", "built in batch 27"),
    "common-cold-disease": ("nose-sickness", "built in batch 27"),
    "shoulderblade": ("shoulder-plate", "built in batch 27"),
    "nasal-mucus-snot": ("snot", "built in batch 27"),
    "dribble": ("drool", "built in batch 27"),
    "blood-vessel": ("vein", "built in batch 27"),
    "copulate": ("mate-v", "built in batch 27"),
    "piss": ("urinate", "built in batch 27"),
    "shit-defecate": ("dung", "built in batch 27"),
    "eyebrow": ("brow", "built in batch 27"),
    "be-born": ("born", "built in batch 27"),
    "palm-of-hand": ("palm", "built in batch 27"),
    "fingernail": ("nail", "built in batch 27"),
    "nape-of-neck": ("nape", "built in batch 27"),
    "wake-up": ("wake", "built in batch 27"),
    "sick": ("ill", "built in batch 27"),
    "swelling": ("swell-act", "built in batch 27"),
    "disease": ("illness", "built in batch 27"),
    "hiccough": ("hiccup", "built in batch 27"),
    "older-sibling": ("elder-sibling", "built in batch 27"),
    "sibling's-child": ("niece-nephew", "built in batch 27"),
    "stepmother": ("step-mother", "built in batch 27"),
    "stepfather": ("step-father", "built in batch 27"),
    "stepdaughter": ("step-daughter", "built in batch 27"),
    "stepson": ("step-son", "built in batch 27"),
    "grandparents": ("grandparent", "built in batch 27"),
    "parents-in-law": ("in-law", "built in batch 27"),
    "descendants": ("descendant", "built in batch 27"),
    "parents": ("parent", "built in batch 27"),
    "twins": ("twin", "built in batch 27"),
    "baby": ("infant", "built in batch 27"),
    "grandfather": ("grandparent", "built in batch 27"),
    "grandson": ("grandchild", "built in batch 27"),
    "granddaughter": ("grandchild", "built in batch 27"),
    "relatives": ("blood-kin", "built in batch 27"),
    "younger-brother": ("younger-sibling", "built in batch 27"),
    "younger-sister": ("younger-sibling", "built in batch 27"),
    "widower": ("widow", "built in batch 27"),
    "paternal-uncle-father's-brother": ("fathers-sibling", "built in batch 27"),
    "paternal-aunt-father's-sister": ("fathers-sibling", "built in batch 27"),
    "maternal-uncle-mother's-brother": ("mothers-sibling", "built in batch 27"),
    "maternal-aunt-mother's-sister": ("mothers-sibling", "built in batch 27"),
    "father-in-law-of-woman": ("in-law", "built in batch 27"),
    "father-in-law-of-man": ("in-law", "built in batch 27"),
    "mother-in-law-of-woman": ("in-law", "built in batch 27"),
    "mother-in-law-of-man": ("in-law", "built in batch 27"),
    "daughter-in-law-of-woman": ("child-in-law", "built in batch 27"),
    "daughter-in-law-of-man": ("child-in-law", "built in batch 27"),
    "son-in-law-of-woman": ("child-in-law", "built in batch 27"),
    "son-in-law-of-man": ("child-in-law", "built in batch 27"),
    "married-man": ("adun", "built in batch 27"),
    "married-woman": ("adun'a", "built in batch 27"),
    "rye": ("hill-grain", "built in batch 27"),
    "oat": ("hill-grain", "built in batch 27"),
    "maize": ("desert-grain", "built in batch 27"),
    "millet": ("hill-grain", "built in batch 27"),
    "barley": ("hill-grain", "built in batch 27"),
    "rice": ("water-grain", "built in batch 27"),
    "wheat": ("desert-grain", "built in batch 27"),
    "nettle": ("burn-leaf", "built in batch 27"),
    "pine": ("needle-tree", "built in batch 27"),
    "fir": ("needle-tree", "built in batch 27"),
    "fig": ("sweet-fruit", "built in batch 27"),
    "potato": ("root-crop", "built in batch 27"),
    "mushroom": ("fungus", "built in batch 27"),
    "oak": ("hard-tree", "built in batch 27"),
    "acorn": ("hard-tree-nut", "built in batch 27"),
    "sow-seeds": ("plant-v", "built in batch 27"),
    "bean": ("pod-seed", "built in batch 27"),
    "grape": ("vine-fruit", "built in batch 27"),
    "grapevine": ("vine", "built in batch 27"),
    "olive": ("oil-fruit", "built in batch 27"),
    "palm-tree": ("fan-tree", "built in batch 27"),
    "shovel": ("spade", "built in batch 27"),
    "plough": ("plow", "built in batch 27"),
    "vegetables": ("vegetable", "built in batch 27"),
    "sickle-or-scythe": ("sickle", "built in batch 27"),
    "flax-or-linen": ("fibre-plant", "built in batch 27"),
    "put-on": ("dress", "built in batch 27"),
    "stocking": ("foot-cloth", "built in batch 27"),
    "coat": ("cloak", "built in batch 27"),
    "tailor": ("sew-er", "built in batch 27"),
    "ornament": ("adornment", "built in batch 27"),
    "headgear": ("hat", "built in batch 27"),
    "headband-or-headdress": ("headband", "built in batch 27"),
    "fireplace": ("hearth", "built in batch 27"),
    "cookhouse": ("kitchen", "built in batch 27"),
    "padlock": ("lock", "built in batch 27"),
    "yard": ("courtyard", "built in batch 27"),
    "dwell-live-reside": ("live", "built in batch 27"),
    "embers": ("ember", "built in batch 27"),
    "precipice": ("cliff", "built in batch 27"),
    "savanna": ("grassland", "built in batch 27"),
    "arctic-lights": ("aurora", "built in batch 27"),
    "bolt-of-lightning": ("lightning", "built in batch 27"),
    "flowing-body-of-water": ("river", "built in batch 27"),
    "midday": ("noon", "built in batch 27"),
    "for-a-long-time": ("long-while", "built in batch 27"),
    "be-late": ("late", "built in batch 27"),
    "autumn": ("harvest-season", "built in batch 27"),
    "summer": ("hot-season", "built in batch 27"),
    "winter": ("cold-season", "built in batch 27"),
    "immediately": ("at-once", "built in batch 27"),
    "mortar": ("mortar-bowl", "built in batch 27"),
    "dish": ("plate", "built in batch 27"),
    "beverage": ("drink", "built in batch 27"),
    "alcohol-fermented-drink": ("intoxicant", "built in batch 27"),
    "dinner-supper": ("supper", "built in batch 27"),
    "wine": ("vine-drink", "built in batch 27"),
    "beer": ("grain-drink", "built in batch 27"),
    "be-hungry": ("hungry", "built in batch 27"),
    "be-thirsty": ("thirsty", "built in batch 27"),
    "roast-or-fry": ("roast", "built in batch 27"),
    "pepper": ("spice", "built in batch 27"),
    "misplace": ("lose", "built in batch 27"),
    "oar": ("paddle", "built in batch 27"),
    "hang-up": ("hang", "built in batch 27"),
    "sculptor": ("sculpt-er", "built in batch 27"),
    "blacksmith": ("smith", "built in batch 27"),
    "pull-off-skin": ("flay", "built in batch 27"),
    "come-back": ("return", "built in batch 27"),
    "port": ("harbor", "built in batch 27"),
    "drive": ("drive-beasts", "built in batch 27"),
    "sailcloth": ("sail", "built in batch 27"),
    "carry-in-hand": ("carry-hand", "built in batch 27"),
    "carry-on-shoulder": ("carry-shoulder", "built in batch 27"),
    "carry-on-head": ("carry-head", "built in batch 27"),
    "carry-under-arm": ("carry-arm", "built in batch 27"),
    "drip-emit-liquid": ("drip", "built in batch 27"),
    "twist-around": ("twist", "built in batch 27"),
    "row": ("row-v", "built in batch 27"),
    "weapons": ("weapon", "built in batch 27"),
    "armour": ("armor", "built in batch 27"),
    "fisherman": ("fisher", "built in batch 27"),
    "native-country": ("homeland", "built in batch 27"),
    "chieftain": ("clan-head", "built in batch 27"),
    "boundary": ("border", "built in batch 27"),
    "country": ("nation", "built in batch 27"),
    "neighbour": ("neighbor", "built in batch 27"),
    "hinder-or-prevent": ("prevent", "built in batch 27"),
    "hire-or-rent": ("hire", "built in batch 27"),
    "be-silent": ("silent", "built in batch 27"),
    "speech": ("speak-act", "built in batch 27"),
    "brass-instrument-horn-or-trumpet": ("war-horn", "built in batch 27"),
    "deceit": ("deceive", "built in batch 27"),
    "anxiety": ("worry", "built in batch 27"),
    "happy": ("joyful", "built in batch 27"),
    "hate": ("hatred", "built in batch 27"),
    "fault": ("mistake", "built in batch 27"),
    "adultery": ("infidelity", "built in batch 27"),
    "plaintiff": ("accuser", "built in batch 27"),
    "convict": ("condemn", "built in batch 27"),
    "adjudicate": ("judge", "built in batch 27"),
    "wages": ("wage", "built in batch 27"),
    "pick-up": ("lift", "built in batch 27"),
    "pupil-student": ("student", "built in batch 27"),
    "manner": ("way", "built in batch 27"),
    "how-many-pieces": ("how-many", "built in batch 27"),
    "abstain-from-food": ("fasting", "built in batch 27"),
    "soul": ("katra", "built in batch 27"),
    "holy": ("sacred", "built in batch 27"),
    "church": ("temple", "built in batch 27"),
    "initiation-ceremony": ("initiation", "built in batch 27"),
    "toilet": ("toilet-e", "built in batch 27"),
    "airplane": ("aircraft", "built in batch 27"),
    "walking-stick": ("stick", "built in batch 27"),
    "mud-brick": ("adobe", "built in batch 27"),
    "spider-web": ("spider-web", "built in batch 27"),
    "cattle": ("cattle", "built in batch 27"),
    "grasshopper": ("leap-insect", "built in batch 28"),
    "goat": ("hill-beast", "built in batch 28"),
    "mosquito": ("blood-insect", "built in batch 28"),
    "wasp": ("sting-insect", "built in batch 28"),
    "tick": ("blood-louse", "built in batch 28"),
    "snail": ("shell-worm", "built in batch 28"),
    "cockroach": ("night-insect", "built in batch 28"),
    "butterfly": ("bright-wing", "built in batch 28"),
    "bear": ("wild-sehlat", "built in batch 28"),
    "dove": ("grey-bird", "built in batch 28"),
    "donkey": ("pack-beast", "built in batch 28"),
    "camel": ("pack-beast", "built in batch 28"),
    "eagle": ("raptor", "built in batch 28"),
    "beeswax": ("wax", "built in batch 28"),
    "deer": ("fleet-beast", "built in batch 28"),
    "young-goat-kid": ("hill-beast-young", "built in batch 28"),
    "centipede": ("many-foot", "built in batch 28"),
    "muroid-mouse-or-rat": ("small-burrower", "built in batch 28"),
    "crustaceans-prawns-or-shrimp": ("sea-insect", "built in batch 28"),
    "male-goat": ("hill-beast-male", "built in batch 28"),
    "female-goat": ("hill-beast-female", "built in batch 28"),
    "movie": ("moving-image", "built in batch 28"),
    "police": ("security-guard", "built in batch 28"),
    "car": ("ground-car", "built in batch 28"),
    "telephone": ("far-voice", "built in batch 28"),
    "television": ("far-sight", "built in batch 28"),
    "radio": ("far-voice", "built in batch 28"),
    "injection": ("injector", "built in batch 28"),
    "gun": ("energy-weapon", "built in batch 28"),
    "cannon-or-gun": ("energy-weapon", "built in batch 28"),
    "spread-out": ("widen", "built in batch 28"),
    "rug": ("floor-cloth", "built in batch 28"),
    "netbag": ("net-bag", "built in batch 28"),
    "cut-down": ("fell", "built in batch 28"),
    "sled": ("sand-sled", "built in batch 28"),
    "molar-tooth": ("molar", "built in batch 28"),
    "springtime": ("bloom-season", "built in batch 28"),
    "draw-milk": ("milk-v", "built in batch 28"),
    "coffee": ("spice-tea", "built in batch 28"),
    "king": ("ruler", "built in batch 28"),
    "queen": ("ruler", "built in batch 28"),
    "prince-ruler": ("ruler", "built in batch 28"),
    "emperor": ("ruler", "built in batch 28"),
    "look-for": ("search", "built in batch 28"),
    "motor": ("engine", "built in batch 28"),
    "rodent": ("burrower", "built in batch 28"),
    "locust": ("swarm-insect", "built in batch 28"),
    "rat": ("large-burrower", "built in batch 28"),
    "bedbug": ("biting-insect", "built in batch 28"),
    "caterpillar": ("larva", "built in batch 28"),
    "leech": ("blood-worm", "built in batch 28"),
    "water-leech": ("blood-worm", "built in batch 28"),
    "earthworm": ("soil-worm", "built in batch 28"),
    "dragonfly": ("long-wing", "built in batch 28"),
    "cricket": ("singing-insect", "built in batch 28"),
    "wild-dog": ("wild-hound", "built in batch 28"),
    "wolf-like-animal": ("wild-hound", "built in batch 28"),
    "chicken-chick": ("chick", "built in batch 28"),
    "lentils": ("pod-seed", "built in batch 28"),
    "pea": ("pod-seed", "built in batch 28"),
    "hemp": ("fibre-plant", "built in batch 28"),
    "cotton-wool": ("fibre-plant", "built in batch 28"),
    "cabbage": ("leaf-vegetable", "built in batch 28"),
    "onion": ("bulb", "built in batch 28"),
    "garlic": ("bulb", "built in batch 28"),
    "plant-stem": ("stem", "built in batch 28"),
    "spike": ("grain-head", "built in batch 28"),
    "chaff-husk": ("chaff", "built in batch 28"),
    "rice-husk": ("chaff", "built in batch 28"),
    "bran": ("chaff", "built in batch 28"),
    "harvest-crops": ("harvest", "built in batch 28"),
    "put-out-to-pasture": ("to-pasture", "built in batch 28"),
    "plough-instrument": ("plow", "built in batch 28"),
    "till": ("plow", "built in batch 28"),
    "bush": ("shrub", "built in batch 28"),
    "mold-get-rotten": ("mould-growth", "built in batch 28"),
    "sprout-shoot": ("sprout", "built in batch 28"),
    "pull-up-weeds": ("weed-pull", "built in batch 28"),
    "be-angry": ("anger", "built in batch 28"),
    "become-angry": ("anger-grow", "built in batch 28"),
    "revenge": ("vengeance", "built in batch 28"),
    "happiness": ("joy", "built in batch 28"),
    "commend": ("praise", "built in batch 28"),
    "handsome": ("beautiful", "built in batch 28"),
    "triumph": ("victory", "built in batch 28"),
    "concentration": ("focus", "built in batch 28"),
    "discipline": ("self-control", "built in batch 28"),
    "cheerful": ("joyful", "built in batch 28"),
    "brutal": ("cruel", "built in batch 28"),
    "boring": ("dull", "built in batch 28"),
    "merry": ("joyful", "built in batch 28"),
    "scared": ("fearful", "built in batch 28"),
    "sad": ("sorrowful", "built in batch 28"),
    "courage": ("bravery", "built in batch 28"),
    "shy-or-ashamed": ("shy", "built in batch 28"),
    "make-angry-annoy": ("annoy", "built in batch 28"),
    "interest-feeling": ("curiosity", "built in batch 28"),
    "misery": ("sadness", "built in batch 28"),
    "identical": ("same", "built in batch 28"),
    "get-wet": ("wet-v", "built in batch 28"),
    "good-looking": ("beautiful", "built in batch 28"),
    "hearing-aural-sense": ("hear-act", "built in batch 28"),
    "seeing-visual-sense": ("vision", "built in batch 28"),
    "smelling-olfactory-sense": ("smell-act", "built in batch 28"),
    "odor-smell": ("odor", "built in batch 28"),
    "feeling-sore": ("ache", "built in batch 28"),
    "hoarfrost": ("frost", "built in batch 28"),
    "brilliant": ("bright", "built in batch 28"),
    "damp": ("humid", "built in batch 28"),
    "shape": ("form", "built in batch 28"),
    "grey": ("gray", "built in batch 28"),
    "rock": ("stone", "built in batch 28"),
    "pebbles": ("pebble", "built in batch 28"),
    "meteoroid-shooting-or-shining-star": ("shooting-star", "built in batch 28"),
    "milky-way": ("star-river", "built in batch 28"),
    "tornado": ("dust-devil", "built in batch 28"),
    "sunny-day": ("sunny", "built in batch 28"),
    "cloudy-day": ("clouded", "built in batch 28"),
    "sand-hill": ("dune", "built in batch 28"),
    "precipice-or-slope": ("slope", "built in batch 28"),
    "shore-of-sea": ("coast", "built in batch 28"),
    "shore-of-lake": ("lakeshore", "built in batch 28"),
    "coral-rock": ("reef", "built in batch 28"),
    "heat-up": ("warm-v", "built in batch 28"),
    "cool-down": ("cool-v", "built in batch 28"),
    "trench-fosse": ("ditch", "built in batch 28"),
    "dinner-main-meal": ("supper", "built in batch 28"),
    "viands-provisions": ("ration-n", "built in batch 28"),
    "liquor": ("intoxicant", "built in batch 28"),
    "consume-drink-or-eat": ("eat", "built in batch 28"),
    "soak-verb": ("wet-v", "built in batch 28"),
    "become-sour": ("ferment", "built in batch 28"),
    "spoil-become-spoiled": ("rot-v", "built in batch 28"),
    "machete": ("long-knife", "built in batch 28"),
    "large-bowl": ("bowl", "built in batch 28"),
    "earthen-jug": ("jug", "built in batch 28"),
    "chicken-egg": ("egg", "built in batch 28"),
    "fatigue": ("tired-ness", "built in batch 28"),
    "awake": ("awakened", "built in batch 28"),
    "poisonous": ("venomous", "built in batch 28"),
    "blind-person": ("blind-one", "built in batch 28"),
    "deaf-person": ("deaf-one", "built in batch 28"),
    "old-person": ("old-one", "built in batch 28"),
    "mother-in-law": ("in-law", "built in batch 28"),
    "father-in-law": ("in-law", "built in batch 28"),
    "son-in-law": ("child-in-law", "built in batch 28"),
    "daughter-in-law": ("child-in-law", "built in batch 28"),
    "brother-in-law": ("sibling-in-law", "built in batch 28"),
    "sister-in-law": ("sibling-in-law", "built in batch 28"),
    "paternal-aunt": ("fathers-sibling", "built in batch 28"),
    "maternal-aunt": ("mothers-sibling", "built in batch 28"),
    "maternal-grandmother": ("grandparent", "built in batch 28"),
    "maternal-grandfather": ("grandparent", "built in batch 28"),
    "bad-person": ("bad-one", "built in batch 28"),
    "brave-person": ("brave-one", "built in batch 28"),
    "rainy-season": ("bloom-season", "built in batch 28"),
    "monsoon-season": ("bloom-season", "built in batch 28"),
    "instantly-immediately": ("at-once", "built in batch 28"),
    "atop": ("above", "built in batch 28"),
    "broad": ("wide", "built in batch 28"),
    "coarse": ("rough", "built in batch 28"),
    "base": ("bottom", "built in batch 28"),
    "lower-part": ("bottom", "built in batch 28"),
    "altitude": ("height", "built in batch 28"),
    "breadth": ("width", "built in batch 28"),
    "column": ("post", "built in batch 28"),
    "seat": ("chair", "built in batch 28"),
    "barn-or-shed": ("granary", "built in batch 28"),
    "dispel": ("scatter", "built in batch 28"),
    "thrust": ("push", "built in batch 28"),
    "traverse": ("cross", "built in batch 28"),
    "move-quickly": ("hurry", "built in batch 28"),
    "connect": ("join", "built in batch 28"),
    "carry-on-back": ("carry-back", "built in batch 28"),
    "carry-person-on-back": ("carry-back", "built in batch 28"),
    "sit-down": ("sit", "built in batch 28"),
    "check": ("examine", "built in batch 28"),
    "smart": ("clever", "built in batch 28"),
    "be-ignorant": ("ignorant", "built in batch 28"),
    "much": ("many", "built in batch 28"),
    "many-pieces": ("many", "built in batch 28"),
    "by-heart": ("memorize", "built in batch 28"),
    "competence": ("skill", "built in batch 28"),
    "experienced": ("skilled", "built in batch 28"),
    "gratis-of-charge": ("free-of-charge", "built in batch 28"),
    "warehouse": ("storehouse", "built in batch 28"),
    "rich-person": ("wealthy-person", "built in batch 28"),
    "rent-something": ("hire", "built in batch 28"),
    "possessions": ("possession", "built in batch 28"),
    "acquire-something": ("get", "built in batch 28"),
    "make-a-speech": ("oration", "built in batch 28"),
    "goodbye": ("farewell", "built in batch 28"),
    "be-called-by-name": ("call-by-name", "built in batch 28"),
    "battle-cry-war-whoop": ("war-cry", "built in batch 28"),
    "howling": ("howl", "built in batch 28"),
    "quilt": ("blanket", "built in batch 28"),
    "headdress": ("headband", "built in batch 28"),
    "sandals": ("sandal", "built in batch 28"),
    "straw-sandal": ("sandal", "built in batch 28"),
    "shawl": ("scarf", "built in batch 28"),
    "scarf-or-turban": ("scarf", "built in batch 28"),
    "wristband": ("bracelet", "built in batch 28"),
    "armlet": ("bracelet", "built in batch 28"),
    "disgrace": ("shame", "built in batch 28"),
    "donate": ("give", "built in batch 28"),
    "care-for": ("watch-over", "built in batch 28"),
    "subjugate": ("conquer", "built in batch 28"),
    "tribe": ("clan", "built in batch 28"),
    "receive-visitors": ("host-v", "built in batch 28"),
    "baker": ("bake-er", "built in batch 28"),
    "encounter-meet": ("meet", "built in batch 28"),
    "dispute": ("argue", "built in batch 28"),
    "team": ("group", "built in batch 28"),
    "nomadize": ("wander", "built in batch 28"),
    "winner": ("win-er", "built in batch 28"),
    "assemble-get-together": ("gather", "built in batch 28"),
    "hold-a-meeting": ("meet", "built in batch 28"),
    "interpreter": ("translator", "built in batch 28"),
    "infringe": ("violate", "built in batch 28"),
    "swindle": ("deceive", "built in batch 28"),
    "fraud": ("deceive", "built in batch 28"),
    "hunting-dog": ("hunting-hound", "built in batch 28"),
    "sorcerer": ("magician", "built in batch 28"),
    "spirit": ("katra", "built in batch 28"),
    "witch": ("magician", "built in batch 28"),
    "shaman-folk-healer": ("healer", "built in batch 28"),
    "devil": ("demon", "built in batch 28"),
    "graven-image": ("idol", "built in batch 28"),
    "suckle-breastfeed-nurse": ("nurse-v", "built in batch 28"),
    "lay-verb": ("put", "built in batch 28"),
    "dry-up": ("dry-v", "built in batch 28"),
    "make-dry": ("dry-v", "built in batch 28"),
    "warm-up": ("warm-v", "built in batch 28"),
    "become-sick": ("ill", "built in batch 28"),
    "launder-wash-clothes": ("wash", "built in batch 28"),
}

# Vulcans eat no meat (canon: Spock, Tuvok, T'Pol)
MEAT = {"sausage", "poultry-meat", "pig-fat", "beef", "meat-dishes", "pork", "lean-meat-c3393", "sheep-meat",
        "fat-meat", "capon"}

# Earth creatures and plants whose role a Vulcan kind fills: add the Vulcan counterpart (key -> what to add)
VULCAN_KIND = {
    "horse": "a riding beast of Vulcan", "stallion": "a male riding beast", "mare": "a female riding beast",
    "foal": "a young riding beast", "mule": "a pack beast (pack-beast exists)", "donkey": "a pack beast",
    "camel": "a desert pack beast", "cattle": "herd beasts", "cow": "a herd beast", "bull": "a male herd beast",
    "ox": "a draught beast", "calf": "a young herd beast", "sheep": "a fleece beast", "ram": "a male fleece beast",
    "ewe": "a female fleece beast", "lamb": "a young fleece beast", "goat": "a hill browser",
    "chicken": "a yard fowl", "hen": "a laying fowl", "rooster": "a crowing fowl", "duck": "a water fowl",
    "goose": "a large water fowl", "wolf": "a wild hound", "fox": "a small desert hunter", "cat": "a small house hunter",
    "lion": "a great hunting beast (le-matya exists)", "bear": "a great beast (sehlat-kin)", "deer": "a fleet grazer",
    "rabbit": "a long-eared burrower", "hare": "a long-eared runner", "mouse": "a small burrower",
    "rat": "a large burrower", "rodent": "burrowers", "eagle": "a great bird of prey", "vulture": "a carrion bird",
    "owl": "a night bird", "crow": "a dark carrion bird", "dove": "a small grey bird", "lizard": "a sand lizard",
    "turtle": "a shelled beast", "tortoise": "a desert shelled beast", "frog": "a pool singer",
    "bee": "a honey insect", "beehive": "a honey insect's nest", "wasp": "a stinging insect", "fly": "a fly",
    "mosquito": "a blood-drinking insect", "flea": "a biting insect", "louse": "a louse", "head-louse": "a louse",
    "body-louse": "a louse", "nit": "a louse egg", "tick": "a blood-drinking mite", "termite": "a wood eater",
    "butterfly": "a bright-winged insect", "grasshopper": "a leaping insect", "locust": "a swarming insect",
    "cricket": "a singing insect", "spider-web": "a spinner's web", "snail": "a shelled crawler",
    "centipede": "a many-legged crawler", "scorpion": "a stinger", "caterpillar": "a larva", "larva": "a larva",
    "grub": "a grub", "earthworm": "a soil worm", "leech": "a blood-drinking worm", "firefly": "a light insect",
    "dragonfly": "a long-winged insect", "cockroach": "a scavenging insect", "bedbug": "a biting insect",
    "wheat": "a grain of Vulcan", "barley": "a grain", "millet": "a grain", "oat": "a grain", "rye": "a grain",
    "rice": "a grain", "maize": "a grain", "bean": "a pod seed", "pea": "a pod seed", "lentils": "a pod seed",
    "grape": "a vine fruit", "grapevine": "a fruiting vine", "fig": "a sweet desert fruit", "olive": "an oil fruit",
    "palm-tree": "a desert palm", "pine": "a needle tree", "needle-tree": "a needle tree", "oak": "a hardwood tree",
    "mushroom": "a fungus", "flax-or-linen": "a fibre plant", "cotton-wool": "a fibre plant", "hemp": "a fibre plant",
    "cabbage": "a leaf vegetable", "onion": "a bulb vegetable", "garlic": "a bulb vegetable",
    "wine": "a fermented drink", "beer": "a fermented grain drink", "coffee": "a hot bitter drink",
}

# Earth only: no native word (a Federation-era loan if a story needs one)
EARTH_ONLY = set("""
kangaroo anteater toucan opossum tapir raccoon cormorant parrot coyote buffalo seagull whale freshwater-eel shark
beaver jaguar elephant monkey dolphin chameleon squirrel elk crocodile reindeer quail stingray gazelle otter porpoise
wallaby flying-fox agouti capybara curassow paca piranha howler-monkey spider-monkey collared-peccary
white-lipped-peccary guan chiggoe-jigger-flea cebus-monkey guinea-fowl cassowary crayfish possum pelican barbel seal
trout tiger rattlesnake parakeet anaconda-water-boa salmon baboon python iguana alligator hummingbird macaw hedgehog
hyena crane sparrow buzzard duiker armadillo puma coral-snake crested-myna yellow-croaker silkworm guan-or-turkey
turkey coati-coatimundi peccary lobster robin caiman electric-eel kingfisher sloth woodpecker dingo yak male-yak
female-yak pangolin porcupine gibbon carabao water-buffalo raven rhinoceros bird-of-paradise carp-fish crucian-carp
sago-grub cuttlefish emu kangaroo-rat kangaroo-skin penguin swan wombat cuckoo perch-fish pike-fish echidna
white-cockatoo wagtail bandicoot black-cockatoo black-duck monitor-lizard native-cat blue-tongued-skink starfish
pheasant giraffe ladybug bison polar-bear gorilla hippopotamus cheetah hamster meerkat muntjacs wild-boar civet
rice-ear-bug falcon goral hornbill serow flying-squirrel takin jackal lynx peacock weasel sturgeon mallard
american-black-bear antelope zebra shrew mongoose partridge badger guinea-pig marmot budgerigar finch flamingo
nightingale stork chimpanzee grizzly-bear marten catfish albatross ostrich tinamou pacu blue-and-yellow-macaw
hoplias-genus large-bullet-ant pium-simuliidae red-and-green-macaw tayra-eira-barbara red-footed-tortoise panda
red-deer sardine amazonian-manatee walrus dinosaur dolphin-like-whale-dolphin-or-porpoise blackbird canary chipmunk
cod goldfish tuna koala pig boar-male-pig piglet castrated-boar male-pig female-pig pigsty pig-dung
tobacco larch paddy-field sugar-cane sweet-potato banyan yam pumpkin banana chili-pepper cassava coconut citrus-fruit
banana-tree birch bamboo beech tamarind coca coconut-tree betel-pepper-vine betelnut sorghum achiote mangrove taro
plantain swidden-field chonta-palm corn-field shea-nut-tree mahogany-tree alang-alang-grass pandanus cucumber melon
manzanita tule dog-rose spruce groundnut-peanut willow poplar aspen pear spinach lime-fruit tomato baobab-tree
chestnut-tree fraxinus aubergine hawthorn apple okra dandelion sunflower cornflower ribes clove rice-plant soya
soya-bean buckwheat walnut peach persimmon beer-banana chestnut chinese-plum apricot-tree peach-tree lotus
sweet-olive mugwort radish mandarine breadfruit sago-palm mango acai-palm tucuma-palm pineapple cashew cocoa-bean
papaya bamboo-shoot kapok-tree ginger jackfruit plum-blossom apricot-blossom peach-blossom sweet-olive-flower
unhusked-rice glutinous-rice cherry watermelon litchi sesame turmeric cauliflower eucalypt sugar-palm lontar-palm
moringa-tree green-coconut ripe-coconut highland-barley carrot lemon strawberry gebang-palm plantago coriander cypress
kiwifruit maple-tree prickly-ash bitter-buckwheat finger-millet foxtail-millet job's-tears hops elm wild-rice
rice-straw muer-fungus wax-gourd avocado broccoli celery courgette lettuce apricot pomegranate rice-seedling
raspberry grapefruit-or-pomelo miriti-palm almond broad-bean cranberry calabash peach-palm genipa babassu-palm
brazil-nut brazilian-cedar cecropia inga-genus mountain-soursop-annona-montana agave artichoke parsley plum cedar
beetroot cork turnip ramie
manioc-bread mead banisterium manioc-flour chicha baozi soya-sauce mantou wanton chopsticks congee wok sago opium
pretzel coconut-shell-ladle rum cooked-corn chew-betel sichuan-pepper rice-steamer tofu chocolate tapioca tortilla
sandwich cooked-rice rice-flour uncooked-rice cow-milk
""".split())


def senses(gloss):
    g = re.sub(r"\(.*?\)", "", (gloss or "").lower())
    return {re.sub(r"^(to|a|an|the)\s+", "", s.strip()) for s in re.split(r"[;,/]| or ", g) if s.strip()}


def audit():
    with open(ROOT / "lexicon" / "lexicon.csv", newline="", encoding="utf-8") as f:
        lex = list(csv.DictReader(f))
    keys = {r["key"] for r in lex}
    have = set()
    for r in lex:
        have |= senses(r["gloss"])
    with open(CONCEPTS, newline="", encoding="utf-8") as f:
        concepts = sorted(csv.DictReader(f), key=lambda c: (int(c["tier"]), c["field"], int(c["rank"])))
    out = []
    for c in concepts:
        if c["key"] in keys or senses(c["gloss"]) & have:
            mark, note = "covered", ""
        elif c["key"] in COVERED_BY and COVERED_BY[c["key"]][0] in keys:
            mark, note = "covered", COVERED_BY[c["key"]][1]
        elif c["key"] in MEAT:
            mark, note = "skip", "meat: Vulcans eat no meat (canon)"
        elif c["key"] in VULCAN_KIND:
            mark, note = "vulcan-kind", VULCAN_KIND[c["key"]]
        elif c["key"] in EARTH_ONLY:
            mark, note = "skip", "Earth only"
        else:
            mark, note = "add", ""
        out.append({**c, "mark": mark, "note": note})
    return out, len(lex)


def write(rows, words):
    by_tier = collections.defaultdict(collections.Counter)
    for r in rows:
        by_tier[int(r["tier"])][r["mark"]] += 1
    lines = ["# Coverage: the everyday meanings Vulcan has a word for", "",
             f"Written by `tools/coverage.py` from `lexicon/lexicon.csv` ({words:,} entries) and the UTP's shared concept list",
             "(`utp/concepts/concepts.csv`). **add**: grow it, built from older words where possible. **vulcan-kind**: an Earth",
             "creature or plant whose role a Vulcan kind fills; add the Vulcan counterpart. **skip**: Earth only, or meat (Vulcans",
             "eat no meat); a Federation-era loan only if a story needs it. The decisions are in the tool; change them there.", "",
             "| Tier | Concepts | Covered | To add | Vulcan kind | Skip |", "|---|---|---|---|---|---|"]
    for t in sorted(by_tier):
        c = by_tier[t]
        lines.append(f"| {t} | {sum(c.values()):,} | {c['covered']:,} | {c['add']:,} | {c['vulcan-kind']:,} | {c['skip']:,} |")
    for t in sorted(by_tier):
        gaps = [r for r in rows if int(r["tier"]) == t and r["mark"] in ("add", "vulcan-kind")]
        lines += ["", f"## Tier {t}: {len(gaps):,} to add", ""]
        fields = collections.defaultdict(list)
        for r in gaps:
            fields[r["field"]].append(r)
        for fd in sorted(fields, key=lambda f: -len(fields[f])):
            items = [f"{r['key']}" + (f" (Vulcan kind: {r['note']})" if r["mark"] == "vulcan-kind" else "") for r in fields[fd]]
            lines.append(f"- **{fd}** ({len(items)}): " + ", ".join(items))
    skipped = [r for r in rows if r["mark"] == "skip"]
    lines += ["", f"## Skipped: {len(skipped):,}", "",
              "Meat: " + ", ".join(r["key"] for r in skipped if r["note"].startswith("meat")) + ".", "",
              "Earth only: " + ", ".join(r["key"] for r in skipped if r["note"] == "Earth only") + "."]
    (ROOT / "analysis" / "coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return by_tier


if __name__ == "__main__":
    rows, words = audit()
    for t, c in sorted(write(rows, words).items()):
        print(f"tier {t}: {sum(c.values())} concepts, {c['covered']} covered, {c['add']} to add, "
              f"{c['vulcan-kind']} Vulcan kind, {c['skip']} skipped")
    print("wrote analysis/coverage.md")
