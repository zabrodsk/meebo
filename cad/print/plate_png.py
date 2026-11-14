"""Render Meebo printer plate footprints as a PNG, or from a JSON CLI input."""

import argparse
import json
import math
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.patches import Polygon as PolygonPatch, Rectangle
from matplotlib.ticker import MultipleLocator
from shapely.geometry import Polygon


def _duration(seconds):
    minutes = int(math.floor(float(seconds) / 60 + 0.5))
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


def _details(data, total=False):
    fields = []
    if data.get("layer_height") is not None and not total:
        fields.append(f"{data['layer_height']:.2f} mm")
    if data.get("time_s") is not None:
        prefix = "total " if total else ""
        fields.append(prefix + _duration(data["time_s"]))
    if data.get("grams") is not None:
        fields.append(f"{data['grams']:.1f} g")
    return " · ".join(fields)


def _polygons(rings):
    polygons = []
    for ring in rings:
        if len(ring) < 3:
            continue
        polygon = Polygon(ring)
        if not polygon.is_empty and polygon.area > 0:
            polygons.append(polygon)
    return polygons


def render_plate(plate: dict, out_png: str) -> None:
    """Save a top-down plate drawing with millimetre axes and print estimates."""
    width, depth = plate["bed"]
    parts = plate.get("parts", [])
    unplaced = [p["name"] for p in parts if not p.get("placed", True)]
    footer = textwrap.fill("not placed: " + ", ".join(unplaced), width=105)
    footer_lines = footer.count("\n") + 1 if unplaced else 0
    fig, ax = plt.subplots(figsize=(7.5, 7.5), dpi=150, facecolor="white")
    try:
        fig.subplots_adjust(left=0.10, right=0.97, top=0.85,
                            bottom=0.10 + 0.018 * footer_lines)
        title = plate.get("title", "Meebo build plate")
        if not plate.get("fits", True):
            title += " · DOES NOT FIT"
        subtitle = f"bed {width:g}x{depth:g} mm"
        details = _details(plate, total=True)
        if details:
            subtitle += " · " + details
        fig.suptitle(title + "\n" + subtitle, fontsize=12, y=0.97,
                     linespacing=1.6)

        ax.set_facecolor("white")
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlim(-4, width + 4)
        ax.set_ylim(-4, depth + 4)
        ax.set_xlabel("X (mm)", fontsize=9)
        ax.set_ylabel("Y (mm)", fontsize=9)
        ax.tick_params(labelsize=8)
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(MultipleLocator(50))
            axis.set_minor_locator(MultipleLocator(10))
        ax.set_axisbelow(True)
        ax.grid(which="minor", color="#eeeeee", linewidth=0.4)
        ax.grid(which="major", color="#dddddd", linewidth=0.6)
        for spine in ax.spines.values():
            spine.set_visible(False)

        outline = "#424242" if plate.get("fits", True) else "#c62828"
        ax.add_patch(Rectangle((0, 0), width, depth, fill=False,
                               edgecolor=outline, linewidth=1.5, zorder=3))
        margin = plate.get("margin")
        if margin is not None and 0 < margin < min(width, depth) / 2:
            ax.add_patch(Rectangle((margin, margin), width - 2 * margin,
                                   depth - 2 * margin, fill=False,
                                   edgecolor="#999999", linewidth=0.8,
                                   linestyle="--", zorder=2))

        colors = plt.get_cmap("tab10")
        for index, part in enumerate(parts):
            if not part.get("placed", True):
                continue
            polygons = _polygons(part.get("polygons", []))
            if not polygons:
                continue
            color = colors(index % 10)
            edge = tuple(value * 0.65 for value in to_rgb(color))
            for polygon in polygons:
                ax.add_patch(PolygonPatch(list(polygon.exterior.coords),
                                           facecolor=(*color[:3], 0.55),
                                           edgecolor=edge, linewidth=1,
                                           zorder=4))
            center = max(polygons, key=lambda polygon: polygon.area).centroid
            label = part.get("name", "")
            details = _details(part)
            if details:
                label += "\n" + details
            ax.text(center.x, center.y, label, ha="center", va="center",
                    fontsize=7.5, linespacing=1.5, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="white",
                              edgecolor="none", alpha=0.83))
        if unplaced:
            fig.text(0.10, 0.025, footer, fontsize=8, color="#a32222",
                     ha="left", va="bottom")
        fig.savefig(out_png, bbox_inches="tight", facecolor="white")
    finally:
        plt.close(fig)


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plate_json", help="JSON file containing one plate")
    parser.add_argument("out_png", help="Destination PNG path")
    args = parser.parse_args()
    with open(args.plate_json, encoding="utf-8") as source:
        render_plate(json.load(source), args.out_png)


if __name__ == "__main__":
    _main()
