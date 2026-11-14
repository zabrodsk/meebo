"""Three front-face concepts. Each returns the 2D shape to deboss (face coordinates, mm)."""
import math
from shapely.geometry import LineString, box as sbox
from shapely.ops import unary_union
import front_art as fa
from front_art import stroke, dot, text, text_width, STROKE, QS

# digits for the instrument scale (cap height 1.4 x-heights)
DIGITS = {
    '1': (.45, [[(.05, 1.15), (.4, 1.4), (.4, 0)]]),
    '2': (.8, [('arc', .4, 1.0, .4, 160, -25), [(.763, .831), (0, 0), (.8, 0)]]),
    '3': (.8, [('arc', .4, 1.05, .35, 150, -90), ('arc', .4, .35, .35, 90, -150)]),
    '4': (.85, [[(.5, 1.4), (0, .45), (.85, .45)], [(.64, .95), (.64, 0)]]),
    '5': (.8, [[(.72, 1.4), (.14, 1.4), (.1, .82)], ('arc', .4, .45, .42, 135, -150)]),
}
fa.GLYPHS.update(DIGITS)


def rounded_frame(x0, y0, x1, y1, r, w, breaks=()):
    ring = LineString(sbox(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, QS).exterior.coords)
    for b in breaks:
        ring = ring.difference(b)
    lines = [ring] if ring.geom_type == 'LineString' else list(ring.geoms)
    return unary_union([l.buffer(w / 2, QS) for l in lines if l.length > 1])


def instrument():
    """A: three instrument panels (sense / voice / rate), 1-5 numerals round the knob, small wordmark."""
    w = .9
    th_gap = fa.keep_outs()['temp_humidity'].buffer(1.2)
    parts = [
        rounded_frame(-6.8, 41.6, 38.3, 132.6, 6, w, [th_gap]),
        rounded_frame(40.2, 41.6, 106.8, 132.6, 6, w),
        rounded_frame(-6.8, -12.6, 106.8, 39.4, 6, w),
    ]
    kx, ky, _ = fa.KNOB
    r, xh = 22.6, 2.7
    for d, a in zip('12345', [190, 230, 270, 310, 350]):
        cx, cy = kx + r * math.cos(math.radians(a)), ky + r * math.sin(math.radians(a))
        adv = fa.GLYPHS[d][0] * xh
        parts.append(text(d, cx - adv / 2, cy - .7 * xh, xh, w=.9))
    s, xh = 'meebo', 5.
    parts.append(text(s, 104.5 - text_width(s, xh), 47., xh))
    return unary_union(parts)


def grain():
    """B: vertical ribs on the speaker-slot pitch across the whole face, stopping round every opening."""
    w, pitch = 1.0, 3.
    s, xh = 'meebo', 6.
    mark = text(s, 50 - text_width(s, xh) / 2, -9.5, xh)
    stop = unary_union([g.buffer(w / 2 + 1., QS) for g in fa.keep_outs().values()] + [mark.buffer(2.6, QS)])
    region = fa.allowed_region().buffer(-w / 2 - .5, QS)
    ribs = []
    x = 1.5 - pitch * 3
    while x < 108:
        line = LineString([(x, -20), (x, 140)]).intersection(region).difference(stop)
        for seg in ([line] if line.geom_type == 'LineString' else list(getattr(line, 'geoms', []))):
            if seg.length >= 5.:
                ribs.append(seg.buffer(w / 2, QS))
        x += pitch
    return unary_union(ribs + [mark])


def conversation():
    """C: meebo + speech bubble round the speaker, voice waveform along the base, 1-5 bars round the knob."""
    return fa.art_geometry()


CONCEPTS = {'A_instrument': instrument, 'B_grain': grain, 'C_conversation': conversation}
