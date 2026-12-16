"""Each limb's pose box on the 40x36 arena, in tiles: (x0, y0, x1, y1), x1/y1 exclusive.
A pose rewrites map and attribute cells inside its box only; the body outside never changes."""
BOXES = {
    "wolf":   (1, 1, 11, 10),
    "crow":   (15, 0, 24, 8),
    "wasp":   (30, 2, 40, 11),
    "lizard": (0, 17, 9, 26),
    "fish":   (29, 17, 40, 26),
    "tail":   (26, 29, 40, 36),
}
PERSONA = {
    "wolf": "the WOLF head: cheeky and fierce, a scrappy grinning pup with a toothy underbite",
    "crow": "the CROW head: sly and smug, a white-masked crow with a gold beak and a black crest",
    "wasp": "the WASP head: buzzy and hyper, big round eyes, black-and-yellow stripes, twitchy antennae",
    "lizard": "the LIZARD head: a toothy, grinning green lizard, laid-back and a bit goofy",
    "fish": "the FISH head: a goofy, whiskered blue fish with big fins and a wide gaping smile",
    "tail": "the TAIL: a long scaly tail ending in a pink and cream flame-shaped fin",
}
