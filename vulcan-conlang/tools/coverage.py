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
