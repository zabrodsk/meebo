"""Meebo logo concepts. The wordmark is drawn pixel by pixel from the box screen's
own font (Adafruit GFX classic 5x7), so it matches the hardware exactly.

Usage: python3 make_logos.py <glcdfont.c>   -> writes SVGs next to this file
"""
import math
import re
import sys
from pathlib import Path

OUT = Path(__file__).parent
INK, RED, PALE, TINT = "#1b2430", "#e5484d", "#f19a9d", "#fdeaea"
data = [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", open(sys.argv[1]).read().split("{", 1)[1])]


def word(text, x0, y0, px, fill, gap=1):
    """Pixel rects for text in the box font; returns (svg, width)."""
    rects, x = [], x0
    for ch in text:
        for cx, col in enumerate(data[ord(ch) * 5:ord(ch) * 5 + 5]):
            for row in range(8):
                if col >> row & 1:
                    rects.append(f'<rect x="{x + cx * px:g}" y="{y0 + row * px:g}" width="{px * 1.02:g}" height="{px * 1.02:g}"/>')
        x += (5 + gap) * px
    return f'<g fill="{fill}" shape-rendering="crispEdges">{"".join(rects)}</g>', x - x0 - gap * px


# ---- marks, each drawn in a 0..100 box -------------------------------------------
def mark_ring(bg=TINT, dots=PALE, lit=RED, knob=INK):
    """The knob ring: 12 LEDs like the box's knob, one lit like a clock hand, the knob in the middle."""
    out = [f'<rect width="100" height="100" rx="26" fill="{bg}"/>'] if bg else []
    for i in range(12):
        a = math.radians(i * 30 - 90)
        cx, cy = 50 + 31 * math.cos(a), 50 + 31 * math.sin(a)
        on = i in (0, 1, 2)
        out.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{5.2 if on else 4.2}" fill="{lit if on else dots}"/>')
    out.append(f'<circle cx="50" cy="50" r="13" fill="{knob}"/>')
    return "".join(out)


def mark_face(bg=TINT, ink=INK, accent=RED):
    """The box as a face: two pixel eyes and a talk bar for a mouth."""
    p = 10
    pix = lambda x, y, c: f'<rect x="{x}" y="{y}" width="{p}" height="{p}" rx="2" fill="{c}"/>'
    out = [f'<rect width="100" height="100" rx="26" fill="{bg}"/>'] if bg else []
    for x in (30, 60):
        out += [pix(x, 30, ink), pix(x, 40, ink)]
    out += [pix(x, 62, accent) for x in (30, 40, 50, 60)]
    return "".join(out)


def mark_bubble(bg=RED, ink="#ffffff"):
    """A speech bubble with the box font's lowercase m inside."""
    out = [f'<path d="M26 8h48a18 18 0 0 1 18 18v36a18 18 0 0 1-18 18H44l-18 14v-14a18 18 0 0 1-18-18V26A18 18 0 0 1 26 8z" fill="{bg}"/>']
    g, w = word("m", 0, 0, 8, ink)
    out.append(f'<g transform="translate({50 - w / 2:g} 14)">{g}</g>')
    return "".join(out)


CONCEPTS = {"ring": ("Knob ring", mark_ring), "face": ("Box face", mark_face), "bubble": ("Talk bubble", mark_bubble)}


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" role="img" aria-label="{title}">'
            f"<title>{title}</title>{body}</svg>\n")


for key, (name, mark) in CONCEPTS.items():
    # icon only
    (OUT / f"meebo-{key}-icon.svg").write_text(svg(100, 100, mark(), f"Meebo {name} icon"))
    # horizontal: icon 100 high, wordmark 7 pixels tall centred on it
    px = 9
    wm, ww = word("meebo", 0, 0, px, INK)
    body = mark() + f'<g transform="translate(128 {50 - 3.5 * px:g})">{wm}</g>'
    (OUT / f"meebo-{key}-horizontal.svg").write_text(svg(128 + ww, 100, body, "Meebo"))
    # stacked
    px = 6
    wm, ww = word("meebo", 0, 0, px, INK)
    width = max(100, ww)
    body = f'<g transform="translate({(width - 100) / 2:g} 0)">{mark()}</g><g transform="translate({(width - ww) / 2:g} 124)">{wm}</g>'
    (OUT / f"meebo-{key}-stacked.svg").write_text(svg(width, 124 + 7 * px, body, "Meebo"))

wm, ww = word("meebo", 0, 0, 10, INK)
(OUT / "meebo-wordmark.svg").write_text(svg(ww, 80, wm, "Meebo"))
print("wrote", len(list(OUT.glob("*.svg"))), "svgs to", OUT)
