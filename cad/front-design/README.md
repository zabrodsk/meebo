# Meebo front face: debossed art

This folder holds the design proposal for the front face of the Meebo enclosure, built against the archived v7 shell (`cad/out/v7/front_shell.step`, read only). Nothing in `cad/build.py`, `cad/check_fit.py`, `cad/README.md` or `cad/out/` was changed.

All art is debossed 0.8 mm into the 2.2 mm face, so 1.4 mm of solid face remains under every line. There are no raised features, so the shell still prints face-down without supports.

## Concepts

| | Concept | What it is | Render |
|---|---|---|---|
| A | Instrument | Three rounded panel outlines split the face into zones: sense (light, ToF, screen, T&H), voice (speaker, Mute) and rate (mic, knob). Numerals 1–5 sit round the knob and "meebo" goes in the voice panel. | `renders/concept_A_instrument_front.png` |
| B | Grain | Vertical ribs on the 3 mm speaker-slot pitch cover the whole face, so the grille reads as part of one texture. Ribs stop 3 mm short of every opening, and "meebo" sits in a clear band at the bottom. | `renders/concept_B_grain_front.png` |
| C | Conversation (recommended) | "meebo" sits over a speech bubble drawn round the speaker grille, as one logo. A speech waveform runs along the bottom edge, and five radial bars round the knob grow from 1 to 5. | `renders/concept_C_conversation_front.png` |

`renders/layout/*.png` shows each concept in 2D, with the openings, the 2 mm keep-outs (dashed red) and the 4 mm edge margin (dotted).

## Recommendation: C, Conversation

C tells the product story on the face itself: Meebo listens (the waveform), speaks (the bubble round the speaker) and asks for a rating (the 1–5 scale).
- The rating bars use the same rounded-bar shape as the waveform, so the face has one consistent visual language.
- The bubble frames the busiest opening and makes it look intentional.
- The wordmark is part of the bubble lock-up, not a separate label.
- It uses the least groove area of the three (505 mm², against A's 914 and B's 3353 mm²). That means less print risk, and it looks calm in one colour or two.

Why not the others:
- A is the most practical, with labelled numerals, but it looks like a control panel. The T&H keep-out also forces a gap in the top-left frame.
- B looks strong in one colour but busy in two, and its 86 rib pieces make the most slicer work.

Renders of C on the v7 shell:

- `renders/recommended_front.png`: front, two-tone (warm white face, ink art)
- `renders/recommended_three_quarter.png`: 3/4 view on a wall, two-tone
- `renders/recommended_front_single_colour.png`: front, one filament only
- `renders/recommended_three_quarter_graphite.png`: alternative colourway (graphite face, orange art)
- `renders/recommended_detail_wordmark.png`: close-up of the meebo lock-up under raking light

The modules (knob, speaker, screen and so on) are the v7 reference meshes. The knob STL is low-poly, which is why it looks faceted.

## Geometry

| Item | Value |
|---|---|
| Deboss depth | 0.8 mm (4 layers at 0.2 mm); 1.4 mm of face remains |
| Line width | 1.0 mm everywhere (2.5 extrusion widths at a 0.4 mm nozzle); minimum allowed 0.8 mm |
| Lettering | "meebo", hand-drawn monoline geometry. No font file is used: the letters are arcs and lines in `front_art.GLYPHS`, made into round-capped 1.0 mm strokes. |
| Wordmark size | X40.0–80.0, Y121.3–130.6. Same width as the bubble; 6.7 mm visible x-height (5.74 mm at the stroke centreline) |
| Land between letters | 1.0 mm |
| Counters | Smallest closed counter core is 1.87 mm (the eye of "e"); "o" and "b" are 4.7 mm across |
| Speech bubble | Centreline 2.5 mm outside the speaker keep-out (X40.5–79.5, Y80.5–119.5), r7 corners, tail down-right |
| Waveform | 44 rounded bars on a 2.6 mm pitch, spanning X−6.0–106.8 and Y−11.0 to −1.0; 2.1–10 mm tall including the round caps |
| Rating scale | 5 radial bars from r20.5 round the knob, 1.5→5.5 mm long, at 215°, 157.5°, 100°, 42.5° and −15° (1 at lower left, clockwise to 5) |
| Bridging | Printed face-down, each groove floor is a bridge. The widest is 1.0 mm. |

## Two-colour option

The face is on the bed, so the first layers printed are the outside of the face.

| Step | Print height | Model Z (v7) |
|---|---|---|
| Start in the face colour (A) | 0 | 31.46 |
| Change to the art colour (B) | **0.8 mm**, start of layer 5 | **30.66** |
| Optional: change back to A | 1.2 mm, start of layer 7 | 30.26 |

Each groove floor is the first B layer, so the art shows in colour B and the face in colour A, with 0.8 mm of A for opacity. Changing back to A keeps the walls in the face colour. A real layer change also leaves a thin colour line 0.8–1.2 mm deep in the walls of every opening and round the case side, as the graphite render shows. It reads as a deliberate pinstripe.

Without the change back, the whole body behind the face is colour B: a light face plate on a dark body, which also works.

Single colour is fine too: the 0.8 mm grooves read by shadow (`recommended_front_single_colour.png`). A textured PEI bed gives the face a matte grain, and the grooves stay crisp.

Slicer settings:
- Set elephant-foot compensation to about 0.15 mm, so the first layer does not squash into the 1.0 mm grooves.
- Keep the seam off the face.

## Using it from build.py (v8)

Cut the art after every opening is cut and before export:

```python
import sys
sys.path.insert(0, str(ROOT / 'front-design'))
from front_art import apply_front_art

shell = apply_front_art(shell, FACE_OUT)   # only cuts 0.8 mm deboss into the outside face
```

`apply_front_art(shell, face_out_z, geom=None, depth=ART_DEPTH)` cuts `art_geometry()`. It assumes a flat outside face at `face_out_z`, at least 4 mm in from the outer edge.

If v8 changes the outline, update `CASE_W`, `CASE_H`, `CASE_C` and `CASE_R` at the top of `front_art.py`. If any opening changes, update the opening constants (`LIGHT`, `TOF`, `SCREEN`, `MIC`, `TH`, `SPEAKER`, `MUTE`, `RESET`, `KNOB`). Then re-run the checks on the v8 shell:

```python
from front_art import check_2d, check_3d, art_geometry
check_2d(art_geometry())
report, shell = check_3d(shell, FACE_OUT, art_geometry())   # asserts; returns the cut shell
```

Merge note: the Mute icon in `build.py` is debossed only 0.5 mm. With the colour change at 0.8 mm it would stay in the face colour. Deepen it to 0.8 mm so it matches the rest of the art. It is inside the Mute keep-out, so `front_art` does not touch it.

## Self-test

From `cad/`:

```sh
.venv/bin/python front-design/front_art.py            # recommended design on the v7 shell -> selftest.json
.venv/bin/python front-design/build_concepts.py       # all three concepts: checks, STLs in out/, Blender renders
.venv/bin/python front-design/build_concepts.py --no-render
cd front-design && ../.venv/bin/python preview2d.py   # fast 2D layout previews
```

The self-test asserts all of the following:
- Zero overlap with the keep-outs in 2D and 3D. Each keep-out is extruded as a prism through the whole wall and intersected with the cut tool.
- Zero art outside the 4 mm edge margin.
- No line narrower than 0.8 mm (morphological opening).
- No two separate grooves closer than 0.8 mm.
- Every closed counter keeps a core of at least 0.8 mm.
- Depth at most 1.0 mm and less than the wall.
- The volume removed equals area × depth, which proves every cut lands in solid, flat face and none of it crosses an opening or the edge chamfer.
- The shell is still one solid.

Results for C on v7 are in `selftest.json`: 55 pieces, 505.02 mm², removed volume 403.168 mm³ against 403.168 mm³ expected, one solid. All three concepts pass (`concepts_check.json`).

## Where the keep-outs forced compromises

- **T&H keep-out.** The brief's zone runs to Y141, but the front slots end at Y116 (the vents above them are in the top wall). Honouring it blocks the strip above the light and T&H at X22–36.8. The wordmark therefore sits over the bubble rather than across the top. In concept A the sense-panel frame has to break there.
- **Speaker keep-out corners.** The keep-out is square-cornered and therefore conservative. The bubble's rounded corners had to move 2.5 mm out instead of 1.5 mm. That leaves 1.3 mm of solid face between the bubble and the Mute keep-out.
- **Left column.** The keep-outs round the light, ToF, screen and mic touch or overlap, leaving no 2 mm land for icons or labels beside the light or the screen. No Light or Screen icons were possible.
- **Rating scale.** The waveform along the bottom edge stops the scale from wrapping under the knob. It sweeps 230° over the top, from lower left to right.
- **Mute.** The existing Mute icon stays as `build.py` cuts it (see the merge note above).
