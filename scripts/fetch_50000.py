#!/usr/bin/env python3
"""1/50,000現存植生図（埼玉県、調査年度1979-1998）を横瀬町周辺で取得しRAW保存する。

出典: 環境省生物多様性センター、環境ジオポータル、CC BY 4.0
https://geoportal.env.go.jp/datasets/f54e8a7fe71d46e990751a743b412d9a_0/about
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SERVICE = ("https://svr-moej.gisservice.jp/arcgis/rest/services/Hosted/"
           "veg50000_11saitama/FeatureServer/0/query")
BBOX = (139.086759, 35.927225, 139.178644, 36.008907)  # 横瀬町行政界の外接矩形


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "YOKOZE-Atlas-hackathon/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    features, offset = [], 0
    while True:
        params = {
            "where": "1=1",
            "geometry": ",".join(str(v) for v in BBOX),
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "outSR": "4326",
            "resultOffset": str(offset),
            "resultRecordCount": "2000",
            "f": "geojson",
        }
        page = get_json(SERVICE + "?" + urllib.parse.urlencode(params))
        feats = page.get("features", [])
        print(f"offset={offset} fetched={len(feats)}")
        features.extend(feats)
        if len(feats) < 2000:
            break
        offset += 2000

    out = RAW / "veg50000_saitama_yokoze-bbox_raw.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                              ensure_ascii=False), encoding="utf-8")
    meta = {
        "dataset": "現存植生図50000 11埼玉県（1/50,000現存植生図）",
        "catalog": "環境省 環境ジオポータル",
        "dataset_page": "https://geoportal.env.go.jp/datasets/f54e8a7fe71d46e990751a743b412d9a_0/about",
        "license": "CC BY 4.0",
        "survey_years": "1979-1998（個別ポリゴンの作成年度属性なし）",
        "scale": "1/50,000",
        "api_service": SERVICE,
        "query_geometry_bbox_wgs84": list(BBOX),
        "spatial_rel": "esriSpatialRelIntersects",
        "feature_count": len(features),
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "RAWは横瀬町行政界の外接矩形と交差するフィーチャ。町域への切り出しは処理工程で行う。",
    }
    (RAW / "fetch_metadata_50000.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("total:", len(features), "saved:", out, out.stat().st_size)


if __name__ == "__main__":
    main()
