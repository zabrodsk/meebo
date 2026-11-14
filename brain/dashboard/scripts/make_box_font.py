"""Turn the box screen's font (Adafruit GFX classic 5x7, glcdfont.c) into a web font.

Usage: python3 scripts/make_box_font.py <glcdfont.c> src/fonts/meebo-box.woff2
Each glyph is 5 columns x 8 rows, one byte per column, bit 0 at the top, drawn on
a 6-pixel advance like the firmware. Printable ASCII is exported, plus the degree
sign from the font's code page 437 slot (0xF8).
"""
import re
import sys

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

PX = 128          # font units per screen pixel; the em is 8 pixels
ASCENT_ROWS = 7   # rows 0-6 sit above the baseline, row 7 is the descender

src, out = sys.argv[1], sys.argv[2]
data = [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", open(src).read().split("{", 1)[1])]

glyphs, cmap, metrics, outlines = [".notdef", "space"], {32: "space"}, {}, {}
empty = TTGlyphPen(None).glyph()
outlines[".notdef"] = outlines["space"] = empty
metrics[".notdef"] = metrics["space"] = (6 * PX, 0)

for code, slot in [(c, c) for c in range(33, 127)] + [(0xB0, 0xF8)]:
    cols = data[slot * 5:slot * 5 + 5]
    pen = TTGlyphPen(None)
    for x, col in enumerate(cols):
        y = 0
        while y < 8:  # one rectangle per vertical run of lit pixels
            if not col >> y & 1:
                y += 1
                continue
            start = y
            while y < 8 and col >> y & 1:
                y += 1
            x0, x1 = x * PX, (x + 1) * PX + 1  # 1 unit overlap hides seams between columns
            top, bottom = (ASCENT_ROWS - start) * PX, (ASCENT_ROWS - y) * PX
            pen.moveTo((x0, bottom)); pen.lineTo((x0, top)); pen.lineTo((x1, top)); pen.lineTo((x1, bottom)); pen.closePath()
    name = f"uni{code:04X}"
    glyphs.append(name)
    cmap[code] = name
    outlines[name] = pen.glyph()
    metrics[name] = (6 * PX, 0)

fb = FontBuilder(8 * PX, isTTF=True)
fb.setupGlyphOrder(glyphs)
fb.setupCharacterMap(cmap)
fb.setupGlyf(outlines)
fb.setupHorizontalMetrics(metrics)
fb.setupHorizontalHeader(ascent=ASCENT_ROWS * PX, descent=-PX)
fb.setupNameTable({"familyName": "Meebo Box", "styleName": "Regular"})
fb.setupOS2(sTypoAscender=ASCENT_ROWS * PX, sTypoDescender=-PX, usWinAscent=ASCENT_ROWS * PX, usWinDescent=PX)
fb.setupPost()
fb.font.flavor = "woff2" if out.endswith(".woff2") else None
fb.save(out)
print("wrote", out)
