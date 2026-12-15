#!/usr/bin/env python3
"""Medium記事用の図版を作成する（2時期地図・重ね合わせ・比較グラフ）。"""
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from shapely.geometry import shape
from shapely.strtree import STRtree

plt.rcParams["font.family"] = "Noto Serif CJK JP"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

COLORS = {
    "自然林": "#1b5e20", "二次林": "#66bb6a", "植林地": "#2e7d32",
    "市街地等": "#b0bec5", "農耕地（水田・畑）": "#ffee58",
    "農耕地（樹園地）": "#ffb74d", "二次草原（背の低い草原）": "#c5e1a5",
    "二次草原（背の高い草原）": "#aed581", "自然草原": "#dce775",
    "開放水域": "#4fc3f7",
}
# 植林地と二次林を見分けやすくする
COLORS["植林地"] = "#33691e"
COLORS["二次林"] = "#81c784"


def load(name):
    d = json.loads((ROOT / "data/processed" / name).read_text(encoding="utf-8"))
    return [(shape(f["geometry"]), f["properties"]) for f in d["features"]]


def draw(ax, data, title):
    for geom, p in data:
        c = COLORS.get(p["naturalness_class"], "#cccccc")
        for poly in getattr(geom, "geoms", [geom]):
            if poly.geom_type != "Polygon":
                continue
            x, y = poly.exterior.xy
            ax.fill(x, y, color=c, edgecolor="white", linewidth=0.15)
    ax.set_title(title, fontsize=13)
    ax.set_aspect(1.25)
    ax.axis("off")


old = load("YOKOZEatlas2026_morigawa_forest-cover-50000_v0.1.0_MT.geojson")
new = load("YOKOZEatlas2026_morigawa_forest-cover_v0.1.0_MT.geojson")
legend = [Patch(color=COLORS[k], label=k) for k in
          ["植林地", "二次林", "自然林", "市街地等", "農耕地（水田・畑）",
           "農耕地（樹園地）", "二次草原（背の低い草原）", "自然草原", "開放水域"]]

# 図1: 2時期の並列地図
fig, axes = plt.subplots(1, 2, figsize=(11, 5.6))
draw(axes[0], old, "1979-1998調査（1/50,000現存植生図）\n森林 79.5%")
draw(axes[1], new, "2011年作成（1/25,000現存植生図）\n森林 82.4%")
fig.suptitle("横瀬町の植生区分 2時期比較", fontsize=15, y=0.98)
fig.legend(handles=legend, loc="lower center", ncol=5, fontsize=9, frameon=False)
fig.tight_layout(rect=[0, 0.06, 1, 0.94])
fig.savefig(OUT / "fig1_two_periods.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# 図2: 重ね合わせ（森林の変化）
tree = STRtree([g for g, _ in new])
change = []  # (geom, kind)
for og, op in old:
    for idx in tree.query(og, predicate="intersects"):
        ng, np_ = new[idx]
        inter = og.intersection(ng)
        if inter.is_empty or inter.area < 1e-8:
            continue
        of, nf = op["is_forest"], np_["is_forest"]
        kind = ("森林のまま" if of and nf else
                "森林になった" if nf else
                "森林でなくなった" if of else "非森林のまま")
        change.append((inter, kind))
CH = {"森林のまま": "#2e7d32", "森林になった": "#ffee58",
      "森林でなくなった": "#e53935", "非森林のまま": "#eceff1"}
fig, ax = plt.subplots(figsize=(6.4, 5.6))
for geom, kind in change:
    for poly in getattr(geom, "geoms", [geom]):
        if poly.geom_type != "Polygon":
            continue
        x, y = poly.exterior.xy
        ax.fill(x, y, color=CH[kind], edgecolor="none")
ax.set_title("2時期を重ね合わせた森林の変化\n（黄色=新たに森林、赤=森林でなくなった場所）", fontsize=12)
ax.set_aspect(1.25); ax.axis("off")
ax.legend(handles=[Patch(color=v, label=k) for k, v in CH.items()],
          loc="lower center", bbox_to_anchor=(0.5, -0.08), ncol=4, fontsize=9, frameon=False)
fig.tight_layout()
fig.savefig(OUT / "fig2_overlay_change.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# 図3: 区分別 旧vs新 棒グラフ
cmp_ = json.loads((ROOT / "data/processed/comparison.json").read_text(encoding="utf-8"))
rows = cmp_["by_category"]
labels = [r["category"] for r in rows]
y = range(len(labels))
fig, ax = plt.subplots(figsize=(9, 5.2))
ax.barh([i + 0.2 for i in y], [r["old_pct"] for r in rows], height=0.4,
        color="#a5d6a7", label="1979-1998調査")
ax.barh([i - 0.2 for i in y], [r["new_pct"] for r in rows], height=0.4,
        color="#2e7d32", label="2011年")
ax.set_yticks(list(y)); ax.set_yticklabels(labels, fontsize=10)
ax.invert_yaxis()
ax.set_xlabel("町面積に占める割合（%）")
ax.set_title("区分ごとの面積割合: 旧図 vs 2011年", fontsize=13)
for i, r in enumerate(rows):
    ax.text(r["new_pct"] + 0.6, i - 0.2, f'{r["diff_pt"]:+.1f}pt', va="center", fontsize=9)
ax.legend(frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "fig3_category_bars.png", dpi=200, bbox_inches="tight")
plt.close(fig)

print("figures:", sorted(p.name for p in OUT.glob("*.png")))
