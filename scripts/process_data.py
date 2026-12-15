#!/usr/bin/env python3
"""現存植生図2024を横瀬町域で切り出し、森林分類と面積集計を行う。

森林の定義（植生自然度区分による）:
- 自然林: 植生自然度 9
- 二次林: 植生自然度 7（横瀬町周辺に 8 は存在しない）
- 植林地: 植生自然度 6
上記以外は非森林として、植生自然度区分のまま集計する。
面積は JGD2011 平面直角座標系 IX系（EPSG:6677、埼玉県）で計算する。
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
OUT.mkdir(parents=True, exist_ok=True)

to_plane = Transformer.from_crs("EPSG:4326", "EPSG:6677", always_xy=True).transform

FOREST = {"9": "自然林", "7": "二次林", "6": "植林地"}


def area_ha(geom4326):
    return shp_transform(to_plane, geom4326).area / 10_000.0


def main():
    boundary_gj = json.loads((RAW / "YokozeTownBoundary_OSM.geojson").read_text(encoding="utf-8"))
    polys = [shape(f["geometry"]) for f in boundary_gj["features"]
             if f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
    town = unary_union(polys)
    town_area_ha = area_ha(town)
    print(f"town area: {town_area_ha:,.1f} ha")

    raw = json.loads((RAW / "veg2024_kanto_yokoze-bbox_raw.geojson").read_text(encoding="utf-8"))
    out_features = []
    by_category = defaultdict(float)
    by_legend = defaultdict(float)
    years = defaultdict(float)

    for f in raw["features"]:
        geom = shape(f["geometry"])
        clipped = geom.intersection(town)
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
        nat = str(p.get("植生自然度"))
        category = p.get("植生自然度区分") or "不明"
        forest_class = FOREST.get(nat, "非森林")
        by_category[category] += a
        by_legend[p.get("凡例名") or "不明"] += a
        years[str(p.get("作成年度"))] += a
        out_features.append({
            "type": "Feature",
            "geometry": mapping(clipped),
            "properties": {
                "fid": p.get("fid"),
                "legend_code": p.get("凡例コード"),
                "legend_name": p.get("凡例名"),
                "vegetation_class": p.get("植生区分"),
                "naturalness": nat,
                "naturalness_class": category,
                "forest_class": forest_class,
                "is_forest": forest_class != "非森林",
                "survey_year": p.get("作成年度"),
                "area_ha": round(a, 3),
            },
        })

    total_veg_ha = sum(by_category.values())
    forest_ha = sum(v for k, v in by_category.items() if k in ("自然林", "二次林", "植林地"))
    print(f"features in town: {len(out_features)}")
    print(f"vegetation total: {total_veg_ha:,.1f} ha (coverage {total_veg_ha/town_area_ha*100:.2f}%)")
    print(f"forest total: {forest_ha:,.1f} ha ({forest_ha/town_area_ha*100:.1f}% of town)")
    for k, v in sorted(by_category.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v:,.1f} ha ({v/town_area_ha*100:.1f}%)")
    print("years:", dict(years))
    print("top legends:", sorted(by_legend.items(), key=lambda x: -x[1])[:10])

    geojson_name = "YOKOZEatlas2026_morigawa_forest-cover_v0.1.0_MT.geojson"
    (OUT / geojson_name).write_text(
        json.dumps({"type": "FeatureCollection", "features": out_features},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    # 町境界（表示用）
    (OUT / "YOKOZEatlas2026_morigawa_yokoze-boundary_v0.1.0_MT.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [{
            "type": "Feature", "geometry": mapping(town),
            "properties": {"name": "横瀬町", "area_ha": round(town_area_ha, 1)},
        }]}, ensure_ascii=False),
        encoding="utf-8",
    )

    summary = {
        "town_area_ha": round(town_area_ha, 1),
        "vegetation_mapped_ha": round(total_veg_ha, 1),
        "coverage_pct": round(total_veg_ha / town_area_ha * 100, 2),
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
        "survey_years_ha": {k: round(v, 1) for k, v in sorted(years.items())},
        "feature_count": len(out_features),
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT / "YOKOZEatlas2026_morigawa_forest-cover-summary_v0.1.0_MT.csv",
              "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["category", "area_ha", "pct_of_town"])
        for row in summary["by_category"]:
            w.writerow([row["category"], row["area_ha"], row["pct_of_town"]])
    print("written:", geojson_name)


if __name__ == "__main__":
    main()
