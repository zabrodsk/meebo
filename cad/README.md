# Meebo enclosures

For a new build, use the [office print kit](office/). It has a screw-fastened shell, a recessed bottom, two key caps and a corner test.

## Junction landscape design

Meebo is a meeting-room box built from Atech modules in a fully printed PLA case. It lies **flat on a desk**, face up, in landscape. There are no feet: the closed back rests on the table, so pressing the knob or the keys pushes into the desk. The only parts that aren't printed are the Atech modules and a USB-C cable. There are no screws, inserts, glue, magnets, foam or ties.

**Case:** 156 × 114 × 22.1 mm (landscape width × height × depth). The speaker housing pokes 6.56 mm through the face. With the reference geometry the knob cap stands 15.9 mm proud.

![front](front-design/renders/final_front.png)

The renders are in `front-design/renders/`:

| File | View |
|---|---|
| `final_front.png` | Front, two-tone |
| `final_front_single_colour.png` | Front, single colour |
| `final_three_quarter.png` | Three-quarter |
| `final_three_quarter_graphite.png` | Three-quarter, graphite |
| `final_desk.png` | Lying flat on a desk |
| `final_keys_lit.png` | Keys lit |

Viewer: `../viewer.html`. Comparison with v8: `compare/index.html`, served from `honesty-box/` with `python -m http.server`.

Earlier versions are archived with SHA-256 manifests: `out/v8/` (portrait, v8 front art) and `out/v9/` (the portrait draft of the brief's map). `cad-alt/` (Design B) is untouched.

## Port map

The Atech SDK validates this map. Port names are the portrait ones; the board is turned so portrait-top points left.

| Port | Module | Landscape position (seen from the room) | Unplugs (board frame) |
|---|---|---|---|
| 1 | Button: key L, round glow cap | bottom row, 1st | −X |
| 2 | Button: key R, round glow cap | bottom row, 2nd | −X |
| 3–4 | Color Display ST7735 160×80, read landscape | bottom row, 3rd | −X |
| 5–6 | Microphone | bottom right | −X |
| 7 | Light Grid 3×3 | left edge, middle | +Y |
| 8 | USB-C | right side, cable exits sideways | −Y |
| 9–10 | Speaker, through the face | top left | +X |
| 11 | Temp & Humidity, own pocket | top row, between speaker and knob | +X |
| 12 | reset (no module); open Ø2.4 service bore on the centre PCB | the "." of the wordmark | |
| 13–14 | Knob (encoder + push + LED ring) | top right | +X, after USB-C |

**Frames:** all CAD is in the board frame (X right, Y up with port 1 top-left, Z toward the room). The landscape frame is `(X, Y) = (120 − y, x)`. `meebo_layout.py` holds the frame, the map, the hardware placement and every feature's face footprint. `out/meebo_landscape.step` is the assembly turned to its landscape pose.

## Parts list

| Part | Print file | Volume | PLA |
|---|---|---:|---:|
| Front shell, with snaps, springs, stops and art | `out/front_shell_print.stl` | 47.7 cm³ | 59 g |
| Back plate, closed 2 mm ribbed skin | `out/back_plate_print.stl` | 37.7 cm³ | 47 g |
| Key cap ×2, light filament | `out/key_cap_left_print.stl`, `out/key_cap_right_print.stl` | 0.43 cm³ each | 0.5 g each |
| **Set** | **`out/meebo_all_parts_plate.stl`**: all four parts arranged on 233 × 179 mm | **86.3 cm³** | **107 g** solid; ~88 g sliced |
| Test coupons (optional) | `out/snap_coupon_{shell,back}_print.stl`, `out/knob_coupon_{face,back}_print.stl` | 5.9 cm³ | 7 g |

The masses are solid volume × 1.24 g/cm³. The sliced figure is lower because of the infill.

Electronics are the Atech 14-port ESP32-S3 board, plus these modules:
- 2 Buttons
- Color Display
- Microphone
- Light Grid
- USB-C
- Speaker
- Temp & Humidity
- Knob

You also need one USB-C cable.

## Printing (PLA only)

**If you just need STL files:** use `out/meebo_all_parts_plate.stl`. It is the whole box on one plate, already oriented, and it fits any bed of 250 × 210 mm or more. The individual `*_print.stl` files are oriented the same way.

| Part | Orientation (already applied in the STL) | Notes |
|---|---|---|
| Front shell | Face down on the bed | The face is the first layers; all walls and flares are ≤45°; slots, windows and counterbores are short bridges (≤15 mm, the USB throat is 14 mm) |
| Back plate | Flat, rear face down | The ribs, pads and snap ledges grow upward; the ledges' undersides are 45° ramps |
| Key caps | Dome up, standing on the stop ring | Every slope is 38.7°; two 13.4 mm bridges form the contact bars; a brim on the small ring is optional |

Settings (they use the 4 h budget for quality and weight): 0.4 mm nozzle, **0.16 mm layers** (the 0.8 mm art is then exactly 5 layers), **4 walls**, 4 top/bottom layers, **25% infill**, **no supports**. If you're short on time, 0.20 mm and 3 walls also work, and the back may use 0.28 mm. Set elephant-foot compensation to about 0.15 mm so the face art and the bezel rings stay crisp. Print the caps in light or white PLA so the button LED glows through the 0.8 mm skin.

These are PrusaSlicer 2.9.7 estimates for the whole set on one plate (`print/slice.py --layer 0.16`, details in `print/README_print.md`):

| Printer | One plate, 0.16 mm, 4 walls, 25% | One plate, 0.20 mm, 3 walls, 20% |
|---|---|---|
| Bambu P1S/P2S | 2 h 20 min, 88 g | 2 h 07 min, 91 g |
| Prusa Core One | 2 h 40 min, 88 g | 2 h 28 min, 91 g |
| Prusa MK4S | 2 h 48 min, 88 g | 2 h 35 min, 91 g |

All of them are under the 4 h limit. These are slicer estimates, not timed prints.

**Two-colour face (optional):** the face art is debossed 0.8 mm. Change filament at print height 0.8 mm, and optionally change back at 1.2 mm, so the art floors print in the second colour.

**Print the coupons first:** they test the snap catch and the knob opening plus its back support, in your PLA, on your printer.

## Assembly (no tools)

1. Print and test the snap coupon pair: engage and release it by hand. Then print the set.
2. Drop the two key caps into their holes from inside the shell, dome first. Their flanges sit in the counterbores.
3. Lay the back plate flat. Seat the motherboard on its two spring pads between the fences. Plug in the modules per the port map.
4. Lower the shell straight down. The speaker and knob come up through their openings, and the screen and light line up with their windows. Press evenly near the four side catches until they click. Check that both keys click and return, and that the knob turns and pushes freely.
5. Lay Meebo flat on the desk, face up, with the speaker at the top left. Plug in USB-C from the right-hand side.
6. **Service:** unplug USB, release the four side catches (1.1 mm outward) and lift the shell off. Remove USB-C before the knob.

## Key design points

- **Slim, speaker through the face.** The face sits only 0.6 mm above the microphone lid: face inside Z19.9, outside Z22.1. The 40 mm speaker housing passes through a 41.2 mm opening with 0.6 mm lateral clearance all round. The opening has r2.1 corners, concentric with the measured r1.5 housing corners; the brief's r3 would leave only 0.23 mm at the corners. A 1.2 mm skirt deepens the retaining walls to 3.5 mm. The speaker fires into the room, and there is no internal chamber.
- **Knob (`parts/knob.py`, `KNOB_MODE='round'` by default):** see "What the user must measure" below.
  - Ø33 face hole. Clearance is 0.61 mm lateral to the body, 5.8 mm to the cap at rest, through a full 360° rotation sweep and at 0.5 mm push, and 2.45 mm to the LED ring.
  - A +X stop rib (0.61 mm gap) blocks unplugging.
  - Four 1.6 mm back-plate ribs sit 0.30–0.45 mm under the module's overhang, so a push can't flex the board or load the snaps. There is no preload, which matters for PLA creep.
  - `KNOB_MODE='square'` cuts a 41.2 r1 opening plus a skirt for a housing as tall as `KNOB_BODY_TOP_Z`.
- **Keys (`parts/keys.py`):**
  - Separate Ø14 domed caps, 1.5 mm proud of the face, with a 0.8 mm skin and an open light path from the module LED into the dome.
  - Ø15 hole with a 0.5 mm halo, and a debossed Ø17.6 bezel ring.
  - The Ø18 flange is captive in a 0.4 mm counterbore, leaving 1.0 mm of face above it.
  - Travel: 0.2 mm free gap, 0.5 mm to the stop ring, so the switch sees 0.3 mm. No preload.
- **Light (`parts/sensors.py`):**
  - Window 18 × 22 mm at the face, flaring from 17.3 × 19.1 mm at the well bottom, with a 0.8 mm web to the speaker opening.
  - Half-angles: the centre LED is clear to 33.9° (up) and 43.7° from the module top. All nine LEDs are clear to 13.2° (L3 had 7.6°) and 18.5°.
  - Upward is always limited by the protruding speaker housing.
- **T&H pocket (port 11):**
  - 1.0 mm baffles toward the ESP32 and toward the reset cell, following the ESP32 housing edge at 0.4 mm.
  - A full-height +X wall down to the back skin; the speaker skirt closes the fourth side.
  - Six 2 × 14 face vents (163 mm²). No side vents: the side wall is 38 mm away.
  - The back plate is closed, so the pocket breathes only through its face vents.
- **Retention:**
  - Printed 0.8 mm spring bridges on the board housing (×2), the screen rim, the light and the T&H.
  - Where no bridge fits under the slim face there is rigid capture with ≤1.24 mm play: the mic, USB-C and keys, plus the opening walls for the speaker and knob.
  - Every module is blocked within 1 mm of its unplug direction.
- **On the desk:** the closed 2 mm back with three low ribs inside rests flat on the table. The knob sits on four back-plate ribs, so a press goes straight into the desk. The box can't tip, and the extra back material adds weight. `parts/stand.py` (clip-on 18° feet) is kept in the repo but not built.
- **Front art (`front-design/front_art.py`, landscape):**
  - The hand-drawn "meebo." wordmark, with the reset bore as its full stop.
  - A symmetric 1–5 rating gauge round the knob.
  - A 19-bar speech waveform along the bottom edge.
  - A speech bubble round the speaker and the T&H vents, with its tail pointing into the room. It's open on the lower left, where the Light Grid sits 0.8 mm below the speaker opening and no line fits.
  - All of it is 0.8 mm deep with 1.0 mm strokes and ≥2 mm from every opening. The removed volume equals area × depth.

## Verification

Run from `cad/`:

```sh
.venv/bin/python build.py        # builds, exports, renders sections, runs check_fit
.venv/bin/python check_fit.py    # fit + core verification only
.venv/bin/python print/slice.py --printer all
.venv/bin/python front-design/render_final.py
.venv/bin/python visual_assembly.py && (cd out && npx -y @gltf-transform/cli meshopt assembly_visual.glb assembly_visual_web.glb) && .venv/bin/python make_viewer.py
```

Results:

> PASS final: enclosure, parts, coupons and checks; set 86.3 cm3 (107 g PLA). UNVERIFIED: physical fit, print time on hardware, knob height (KNOB_MODE=round).

> ENCLOSURE PASS (final landscape): 4 printed parts, 86.3 cm3 / 107 g PLA; UNVERIFIED physical fit, motherboard mating surfaces, knob height (KNOB_MODE=round), mic inlet, print time on hardware

`out/fit_report.json` holds the following.

**Fit and paths:**
- Zero interference between any two printed parts, between modules, and between printed parts and modules.
- Shell clearance ≥0.4 mm to every module.
- Removal sweeps along each unplug direction.
- USB-C straight and right-angle 50 mm plug sweeps out of the right side.
- Shell lift.

**Mechanisms:**
- The knob checks (rest, push, 360° sweep, removal, capture, pad).
- Key rest, contact and pressed poses, plus capture.
- Light and T&H checks.
- Snap release and engagement sweeps (1.16% local strain in PLA).
- Spring bridges (1.3%).

**Print and other:**
- Screen: zero obstruction over the active area; full-panel half-angle 13.1° through the window.
- Mic-to-speaker grille centres 94.4 mm apart; housings 45.6 mm.
- Every print mesh watertight, one body, at Z0.
- The print budget: ≤4 h, measured with `print/slice.py`.

The art check is in `out/front_art_report.json`.

The envelopes are conservative:
- bboxes, or hulls for USB, T&H and buttons;
- an r1.5 rounded box for the speaker;
- per-body hulls for the motherboard;
- the v8 split for the knob, whose own strip-wise model covers the cap, push and pad.

The checks are geometric. They are not FEA, force or fatigue tests.

## What the user must measure

1. **Knob housing height (decides `KNOB_MODE`).** The reference STL and GLB give a low body (top Z18.46) and a Ø18 cap up to Z38, and the build uses `round` for that. If the real housing is taller, i.e. its top is above the face inside at Z19.9 (it looked as tall as the speaker in the photo), set `KNOB_MODE='square'` and `KNOB_BODY_TOP_Z` to the measured top in `parts/knob.py`, then rebuild. Square mode is checked at 28.66 and 18.46.
2. Measure the cap diameter and how far it stands above the housing, and the push travel (the design assumes 0.5 mm).
3. Measure the board housing roof (the springs assume Z15.50) and the module heights against the reference: mic lid 19.3, button push cap 18.5, light and T&H 18.0.

## Compromises

- **Fewer springs:** the slim face (needed for the speaker-through design and the print budget) leaves no room for spring bridges over the mic (0.6 mm gap), USB-C, keys, speaker and knob. Those are captured rigidly with small play, not by springs.
- **Speaker corners:** the opening corners are r2.1, not the requested r3, to keep 0.6 mm clearance at the corners.
- **Speaker exposure:** the speaker sits outside the case, with no chamber or grille of our own, so its housing is the visible grille. The light's upward viewing angle is capped by the protruding housing; the light is boxed in between the speaker and the keys.
- **Open speech bubble:** the light sits 0.8 mm under the speaker opening, so the bubble can't close below the speaker; it is open on that side. The waveform is short (5.4 mm tall) because of the space between the display and the edge.
- **T&H self-heating:** the T&H sits beside the ESP32 and the speaker amplifier. Expect self-heating offsets; firmware needs calibration or duty-cycled reads.
- **No anti-slip pads:** printed parts only. A PLA back on a desk may slide when the knob is turned firmly; desk friction is untested.
- **Cable:** USB-C exits sideways and is not clamped; a tug on the cable can drag the box.

## Still unverified

- **Physical fit:** fit of the real modules against the reference meshes, header mating (the reference surfaces intersect at the headers) and the real knob height.
- **Printing:** slicer support detection on the final shell, elephant foot, and real print time. The slicer estimates are not timed prints.
- **PLA behaviour:** snap force, cap rattle (0.2 mm free play by design), creep and fatigue in PLA. Print the coupons first.
- **Acoustics and sensing:** the mic inlet location, echo with the speaker outside the case (firmware should gate the mic while it speaks), T&H thermal offset, LED glow through the caps and screen readability.
- **Placement:** desk friction and cable strain.
- **Viewer:** viewer.html was rebuilt but not opened in a browser.
