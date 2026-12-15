#!/usr/bin/env python3
"""2時期の植生ポリゴンを重ね合わせ、区分間の移行面積を計算する。

注意: 縮尺（1/50,000 vs 1/25,000）と凡例体系が異なるため、
移行面積には地図化精度・分類定義の違いによる見かけの変化も含まれる。
面積は JGD2011 平面直角座標系 IX系（EPSG:6677）で計算する。
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as shp_transform
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "processed"
to_plane = Transformer.from_crs("EPSG:4326", "EPSG:6677", always_xy=True).transform


def load(name):
    d = json.loads((OUT / name).read_text(encoding="utf-8"))
    return [(shape(f["geometry"]), f["properties"]) for f in d["features"]]


def main():
    old = load("YOKOZEatlas2026_morigawa_forest-cover-50000_v0.1.0_MT.geojson")
    new = load("YOKOZEatlas2026_morigawa_forest-cover_v0.1.0_MT.geojson")
    tree = STRtree([g for g, _ in new])
    trans = defaultdict(float)
    for og, op in old:
        for idx in tree.query(og, predicate="intersects"):
            ng, np_ = new[idx]
            inter = og.intersection(ng)
            if inter.is_empty:
                continue
            a = shp_transform(to_plane, inter).area / 10_000.0
            if a >= 0.01:
                trans[(op["naturalness_class"], np_["naturalness_class"])] += a

    path = OUT / "YOKOZEatlas2026_morigawa_forest-cover-transition_v0.1.0_MT.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["old_1979-1998_category", "new_2011_category", "area_ha"])
        for (o, n), a in sorted(trans.items(), key=lambda x: -x[1]):
            w.writerow([o, n, round(a, 1)])
    print("saved:", path)
    for (o, n), a in sorted(trans.items(), key=lambda x: -x[1])[:10]:
        print(f"{o} -> {n}: {a:.1f} ha")


if __name__ == "__main__":
    main()
