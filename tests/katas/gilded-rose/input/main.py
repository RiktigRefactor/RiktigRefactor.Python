from gilded_rose import GildedRose, Item

SELL_INS = (11, 10, 6, 5, 1, 0, -1)
QUALITIES = (0, 1, 2, 47, 48, 49, 50, 80)

# After one day: the change of sell_in, and for each of SELL_INS the new quality of each of QUALITIES.
EXPECTED = {
    "Aged Brie": (
        -1,
        [
            (1, 2, 3, 48, 49, 50, 50, 80),
            (1, 2, 3, 48, 49, 50, 50, 80),
            (1, 2, 3, 48, 49, 50, 50, 80),
            (1, 2, 3, 48, 49, 50, 50, 80),
            (1, 2, 3, 48, 49, 50, 50, 80),
            (2, 3, 4, 49, 50, 50, 50, 80),
            (2, 3, 4, 49, 50, 50, 50, 80),
        ],
    ),
    "Backstage passes to a TAFKAL80ETC concert": (
        -1,
        [
            (1, 2, 3, 48, 49, 50, 50, 80),
            (2, 3, 4, 49, 50, 50, 50, 80),
            (2, 3, 4, 49, 50, 50, 50, 80),
            (3, 4, 5, 50, 50, 50, 50, 80),
            (3, 4, 5, 50, 50, 50, 50, 80),
            (0, 0, 0, 0, 0, 0, 0, 0),
            (0, 0, 0, 0, 0, 0, 0, 0),
        ],
    ),
    "Sulfuras, Hand of Ragnaros": (
        0,
        [
            (0, 1, 2, 47, 48, 49, 50, 80),
            (0, 1, 2, 47, 48, 49, 50, 80),
            (0, 1, 2, 47, 48, 49, 50, 80),
            (0, 1, 2, 47, 48, 49, 50, 80),
            (0, 1, 2, 47, 48, 49, 50, 80),
            (0, 1, 2, 47, 48, 49, 50, 80),
            (0, 1, 2, 47, 48, 49, 50, 80),
        ],
    ),
    "Elixir of the Mongoose": (
        -1,
        [
            (0, 0, 1, 46, 47, 48, 49, 79),
            (0, 0, 1, 46, 47, 48, 49, 79),
            (0, 0, 1, 46, 47, 48, 49, 79),
            (0, 0, 1, 46, 47, 48, 49, 79),
            (0, 0, 1, 46, 47, 48, 49, 79),
            (0, 0, 0, 45, 46, 47, 48, 78),
            (0, 0, 0, 45, 46, 47, 48, 78),
        ],
    ),
}

for name, (sell_in_change, qualities_by_sell_in) in EXPECTED.items():
    for sell_in, expected_qualities in zip(SELL_INS, qualities_by_sell_in):
        items = [Item(name, sell_in, quality) for quality in QUALITIES]
        GildedRose(items).update_quality()
        assert tuple(item.quality for item in items) == expected_qualities, (name, sell_in)
        assert all(item.sell_in == sell_in + sell_in_change for item in items), (name, sell_in)
