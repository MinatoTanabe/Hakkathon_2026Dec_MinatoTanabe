#!/usr/bin/env python3
"""1/50,000現存植生図（1979-1998調査）を横瀬町域で切り出し集計し、
2011年作成の1/25,000現存植生図との2時期比較表を作る。

注意: 縮尺（1/50,000 vs 1/25,000）と最小把握単位が異なるため、
面積の差には地図化精度の違いも含まれる。比較は植生自然度の大区分に限る。
面積は JGD2011 平面直角座標系 IX系（EPSG:6677）で計算する。
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform, unary_union

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

to_plane = Transformer.from_crs("EPSG:4326", "EPSG:6677", always_xy=True).transform

# 植生自然度 -> 2011年版と共通の区分名
CATEGORY = {
    "1": "市街地等",
    "2": "農耕地（水田・畑）",
    "3": "農耕地（樹園地）",
    "4": "二次草原（背の低い草原）",
    "5": "二次草原（背の高い草原）",
    "6": "植林地",
    "7": "二次林",
    "9": "自然林",
    "10": "自然草原",
    "99": "開放水域",
}
FOREST = {"9": "自然林", "7": "二次林", "6": "植林地"}


def area_ha(geom4326):
    return shp_transform(to_plane, geom4326).area / 10_000.0


def main():
    boundary_gj = json.loads((RAW / "YokozeTownBoundary_OSM.geojson").read_text(encoding="utf-8"))
    town = unary_union([shape(f["geometry"]) for f in boundary_gj["features"]
                        if f["geometry"]["type"] in ("Polygon", "MultiPolygon")])
    town_area_ha = area_ha(town)

    raw = json.loads((RAW / "veg50000_saitama_yokoze-bbox_raw.geojson").read_text(encoding="utf-8"))
    out_features = []
    by_category = defaultdict(float)
    by_legend = defaultdict(float)

    for f in raw["features"]:
        clipped = shape(f["geometry"]).intersection(town)
        if clipped.is_empty:
            continue
        if clipped.geom_type not in ("Polygon", "MultiPolygon"):
            clipped = unary_union([g for g in getattr(clipped, "geoms", [])
                                     if g.geom_type in ("Polygon", "MultiPolygon")])
            if clipped.is_empty:
                continue
        a = area_ha(clipped)
        if a <= 0:
            continue
        p = f["properties"]
        nat = str(p.get("sz_01"))
        category = CATEGORY.get(nat, "不明")
        forest_class = FOREST.get(nat, "非森林")
        by_category[category] += a
        by_legend[p.get("com_02") or "不明"] += a
        out_features.append({
            "type": "Feature",
            "geometry": mapping(clipped),
            "properties": {
                "id": p.get("id"),
                "legend_code": p.get("com_01"),
                "legend_name": p.get("com_02"),
                "vegetation_class": p.get("veg_02"),
                "naturalness": nat,
                "naturalness_class": category,
                "forest_class": forest_class,
                "is_forest": forest_class != "非森林",
                "survey_year": "1979-1998",
                "area_ha": round(a, 3),
            },
        })

    total_ha = sum(by_category.values())
    forest_ha = sum(v for k, v in by_category.items() if k in ("自然林", "二次林", "植林地"))
    print(f"features in town: {len(out_features)}")
    print(f"mapped: {total_ha:,.1f} ha (coverage {total_ha/town_area_ha*100:.2f}%)")
    print(f"forest: {forest_ha:,.1f} ha ({forest_ha/town_area_ha*100:.1f}%)")
    for k, v in sorted(by_category.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v:,.1f} ha ({v/town_area_ha*100:.1f}%)")
    print("top legends:", sorted(by_legend.items(), key=lambda x: -x[1])[:10])

    name = "YOKOZEatlas2026_morigawa_forest-cover-50000_v0.1.0_MT.geojson"
    (OUT / name).write_text(
        json.dumps({"type": "FeatureCollection", "features": out_features},
                   ensure_ascii=False), encoding="utf-8")

    old_summary = {
        "period_label": "1979-1998調査（1/50,000現存植生図）",
        "town_area_ha": round(town_area_ha, 1),
        "vegetation_mapped_ha": round(total_ha, 1),
        "coverage_pct": round(total_ha / town_area_ha * 100, 2),
        "forest_ha": round(forest_ha, 1),
        "forest_pct_of_town": round(forest_ha / town_area_ha * 100, 1),
        "by_category": [
            {"category": k, "area_ha": round(v, 1),
             "pct_of_town": round(v / town_area_ha * 100, 1)}
            for k, v in sorted(by_category.items(), key=lambda x: -x[1])
        ],
        "top_legends": [
            {"legend_name": k, "area_ha": round(v, 1),
             "pct_of_town": round(v / town_area_ha * 100, 1)}
            for k, v in sorted(by_legend.items(), key=lambda x: -x[1])[:10]
        ],
        "feature_count": len(out_features),
    }
    (OUT / "summary_50000.json").write_text(
        json.dumps(old_summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2時期比較
    new = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    old_map = {r["category"]: r for r in old_summary["by_category"]}
    new_map = {r["category"]: r for r in new["by_category"]}
    cats = sorted(set(old_map) | set(new_map),
                  key=lambda c: -new_map.get(c, {"area_ha": 0})["area_ha"])
    comparison = {
        "old_period": "1979-1998調査（1/50,000現存植生図）",
        "new_period": "2011年作成（1/25,000現存植生図2024収録）",
        "caveat": "縮尺と最小把握単位が異なるため、差には地図化精度の違いも含まれる。大区分の比較に限る。",
        "forest": {
            "old_ha": old_summary["forest_ha"], "old_pct": old_summary["forest_pct_of_town"],
            "new_ha": new["forest_ha"], "new_pct": new["forest_pct_of_town"],
            "diff_ha": round(new["forest_ha"] - old_summary["forest_ha"], 1),
            "diff_pt": round(new["forest_pct_of_town"] - old_summary["forest_pct_of_town"], 1),
        },
        "by_category": [
            {"category": c,
             "old_ha": old_map.get(c, {}).get("area_ha", 0),
             "old_pct": old_map.get(c, {}).get("pct_of_town", 0),
             "new_ha": new_map.get(c, {}).get("area_ha", 0),
             "new_pct": new_map.get(c, {}).get("pct_of_town", 0),
             "diff_ha": round(new_map.get(c, {}).get("area_ha", 0)
                              - old_map.get(c, {}).get("area_ha", 0), 1),
             "diff_pt": round(new_map.get(c, {}).get("pct_of_town", 0)
                              - old_map.get(c, {}).get("pct_of_town", 0), 1)}
            for c in cats
        ],
    }
    (OUT / "comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT / "YOKOZEatlas2026_morigawa_forest-cover-comparison_v0.1.0_MT.csv",
              "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["category", "old_1979-1998_ha", "old_pct", "new_2011_ha",
                    "new_pct", "diff_ha", "diff_pt"])
        for r in comparison["by_category"]:
            w.writerow([r["category"], r["old_ha"], r["old_pct"], r["new_ha"],
                        r["new_pct"], r["diff_ha"], r["diff_pt"]])
    print("comparison forest:", comparison["forest"])


if __name__ == "__main__":
    main()
