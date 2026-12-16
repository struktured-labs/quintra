"""Final limb poses: each limb's picked telegraph and attack, quantized jointly under one tile cap
(the poses share tiles), on the base's palettes and 447 body tiles. Writes final/<limb>_<pose>.png
(the whole arena with that pose in), final/<limb>_<pose>.pkl and final/stats.json."""
import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base as B  # noqa: E402
import limbs as L  # noqa: E402

HERE = B.HERE
CAP = int(sys.argv[1]) if len(sys.argv) > 1 else 40


def main():
    picks = json.loads((HERE / "picks.json").read_text())
    q = B.load()
    body = B.body_tiles(q)
    out = HERE / "final"
    out.mkdir(exist_ok=True)
    stats, all_new = {}, set()
    for limb, pp in picks.items():
        poses = [L.fit_pose(HERE / f"raw/{pp[p]}.png", limb, q) for p in ("telegraph", "attack")]
        st = L.merge_poses(poses, body, q["pals"], CAP)
        for name, cells in zip(("telegraph", "attack"), poses):
            (out / f"{limb}_{name}.pkl").write_bytes(pickle.dumps(cells))
            L.pose_image(q, limb, cells).save(out / f"{limb}_{name}.png")
            all_new |= {B.canon(ix) for (k, p, ix) in cells.values() if k == "art" and B.canon(ix) not in body}
        stats[limb] = {"source": pp, "raw_new": st["raw_new"], "limb_new": st["new"],
                       "telegraph_new": st["per_pose"][0], "attack_new": st["per_pose"][1],
                       "merge_err": st["merge_err"]}
        print(limb, stats[limb], flush=True)
    stats["_total_new_unique"] = len(all_new)
    stats["_cap_per_limb"] = CAP
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print("total new unique tiles (all limbs, all poses):", len(all_new))


if __name__ == "__main__":
    main()
