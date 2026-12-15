#!/usr/bin/env python3
"""横瀬町境界と現存植生図2024（横瀬町周辺）をAPIから取得しRAWとして保存する。

出典:
- 現存植生図2024 関東ブロック（環境省生物多様性センター、環境ジオポータル、CC BY 4.0）
  https://geoportal.env.go.jp/datasets/490a48eaae6d464f8feacc50ad5bf6e5_0/about
- 横瀬町行政界（YOKOZE Atlas 2026 リポジトリ収録のOpenStreetMap由来データ、ODbL）
  https://github.com/furuhashilab/YOKOZEatlas2026
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

BOUNDARY_URL = (
    "https://raw.githubusercontent.com/furuhashilab/YOKOZEatlas2026/main/"
    "data/ysdi/Boudary/YokozeTownBoundary_OSM.geojson"
)
SERVICE = (
    "https://svr-moej.gisservice.jp/arcgis/rest/services/Hosted/"
    "veg2024bk3/FeatureServer/0/query"
)


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "YOKOZE-Atlas-hackathon/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def bbox_of_geojson(gj):
    xs, ys = [], []

    def walk(coords):
        if isinstance(coords[0], (int, float)):
            xs.append(coords[0]); ys.append(coords[1])
        else:
            for c in coords:
                walk(c)

    for f in gj["features"]:
        walk(f["geometry"]["coordinates"])
    return min(xs), min(ys), max(xs), max(ys)


def main():
    boundary = get_json(BOUNDARY_URL)
    (RAW / "YokozeTownBoundary_OSM.geojson").write_text(
        json.dumps(boundary, ensure_ascii=False), encoding="utf-8"
    )
    xmin, ymin, xmax, ymax = bbox_of_geojson(boundary)
    print("boundary bbox:", xmin, ymin, xmax, ymax)

    features = []
    offset = 0
    while True:
        params = {
            "where": "1=1",
            "geometry": f"{xmin},{ymin},{xmax},{ymax}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "outSR": "4326",
            "orderByFields": "fid ASC",
            "resultOffset": str(offset),
            "resultRecordCount": "2000",
            "f": "geojson",
        }
        url = SERVICE + "?" + urllib.parse.urlencode(params)
        page = get_json(url)
        feats = page.get("features", [])
        print(f"offset={offset} fetched={len(feats)}")
        features.extend(feats)
        if len(feats) < 2000:
            break
        offset += 2000

    raw = {"type": "FeatureCollection", "features": features}
    out = RAW / "veg2024_kanto_yokoze-bbox_raw.geojson"
    out.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    meta = {
        "dataset": "現存植生図2024 関東ブロック",
        "catalog": "環境省 環境ジオポータル",
        "dataset_page": "https://geoportal.env.go.jp/datasets/490a48eaae6d464f8feacc50ad5bf6e5_0/about",
        "license": "CC BY 4.0",
        "api_service": SERVICE,
        "query_geometry_bbox_wgs84": [xmin, ymin, xmax, ymax],
        "spatial_rel": "esriSpatialRelIntersects",
        "feature_count": len(features),
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "boundary_source": BOUNDARY_URL,
        "boundary_license": "ODbL (OpenStreetMap contributors)",
        "note": "RAWは横瀬町行政界の外接矩形と交差するフィーチャ。町域への切り出しは処理工程で行う。",
    }
    (RAW / "fetch_metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("total features:", len(features))
    print("saved:", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
