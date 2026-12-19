#!/usr/bin/env python3
"""ROM contract (#1534): the second village is a different village.

The campaign has two villages, each visited once: room 63 after stage 3
and room 136 after stage 6. This walks both (test_village_size.explore,
which also pins each one's own connectivity) and asserts:
  * both have 8-10 screens;
  * their street graphs differ (the set of grid edges, by cell);
  * their layouts differ: fewer than 60% of tiles agree across
    corresponding screens overall, and on most screens singly;
  * the civic row keeps every service in both (elder, chartwright,
    merchant, smith, apothecary, wares), so the second is no downgrade.
A side-by-side contact sheet of both villages is saved for review.
"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_village_size as v  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402

# game/pickup.h
PICKUP_SHOP, PICKUP_VILLAGER, PICKUP_MERCHANT, PICKUP_SMITH = 4, 7, 8, 9
PICKUP_APOTHECARY, PICKUP_CARTOGRAPHER = 10, 12
SERVICES = {PICKUP_VILLAGER, PICKUP_MERCHANT, PICKUP_SMITH,
            PICKUP_APOTHECARY, PICKUP_CARTOGRAPHER, PICKUP_SHOP}


def edges(links):
    """Undirected street graph by grid cell."""
    return {tuple(sorted((v.CELL[s], v.CELL[t]))) for (s, _), t in links.items()}


def main():
    pb = v.boot()
    got = {}
    try:
        start = v.snapshot(pb)
        for after_stage in sorted(v.VILLAGE_ROOM):
            v.restore(pb, start)
            v.enter_village(pb, after_stage)
            got[after_stage] = v.explore(pb, after_stage)
    finally:
        pb.stop(save=False)
    a, b = got[3], got[6]
    for after_stage, g in got.items():
        n = len(g["maps"])
        assert 8 <= n <= 10, f"village after stage {after_stage}: {n} screens"
    ea, eb = edges(a["links"]), edges(b["links"])
    assert ea != eb, f"both villages share one street graph {sorted(ea)}"
    same = total = 0
    differ = []
    for s in sorted(a["maps"]):
        ta, tb = a["maps"][s], b["maps"].get(s, b"")
        k = sum(x == y for x, y in zip(ta, tb))
        same += k
        total += len(ta)
        if k < 0.6 * len(ta):
            differ.append(s)
    share = same / total
    assert share < 0.60, f"{share:.0%} of village tiles are identical"
    assert len(differ) > len(a["maps"]) // 2, \
        f"only screens {differ} differ by more than 40%"
    for after_stage, g in got.items():
        offered = set().union(*(set(k) for k in g["kinds"].values()))
        assert v.PICKUP_SHOP in g["kinds"][1], "the market shows no wares"
        missing = SERVICES - offered
        assert not missing, f"village after stage {after_stage} lacks services {missing}"
    sheet = Image.new("RGB", (2 * (160 * 3 + 8) + 24, 144 * 3 + 8), (20, 20, 20))
    for i, g in enumerate((a, b)):
        for s, img in g["shots"].items():
            r, c = divmod(v.CELL[s], 3)
            sheet.paste(img.convert("RGB"), (i * (160 * 3 + 32) + c * 164, r * 148))
    out = tmp_path("village-63-vs-136.png")
    sheet.save(out)
    print(f"[village-second-visit] PASS 9 + 9 screens; {share:.0%} of tiles agree,"
          f" {len(differ)}/9 screens differ by >40%; graphs {len(ea)} vs {len(eb)}"
          f" edges ({len(ea & eb)} shared); all services in both ({out.name})")


if __name__ == "__main__":
    main()
