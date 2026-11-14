# Meebo print estimates

Run from `cad/` with PrusaSlicer 2.9.7:

```sh
.venv/bin/python print/slice.py --printer all
# Reproduce the preliminary L3 geometry test:
.venv/bin/python print/slice.py --printer all --proxies
# Optional input selection and coupons:
.venv/bin/python print/slice.py --printer coreone --files out/front_shell_print.stl out/back_plate_print.stl
.venv/bin/python print/slice.py --coupons
```

Default inputs are the six named print STLs in `out/`. Coupons are excluded unless requested. Missing default files produce an error. If the front shell is absent, the script automatically uses L3 proxies. `--proxies` forces that test even when the front shell exists. Proxy shell is rotated 180 degrees about X and dropped to Z0; back and caps are dropped to Z0. Current print feet are retained because L3 has no feet. Oriented proxies are saved in `_proxy/`.

These are slicer estimates. Heating, loading, plate changes and machine calibration can add wall time. The preliminary test used a 156 × 114 × 19.1 mm shell, 156 × 114 × 3 mm back, two 18 mm caps, and two **8 mm cube placeholder feet**. Final enclosure geometry must be rerun before accepting the four-hour budget or bed fit.

## Profiles and layouts

All profiles use PLA, 1.75 mm filament, density 1.24 g/cm³, a 0.4 mm nozzle, two perimeters, 15% grid infill, four top and three bottom layers, and no supports, skirt, brim or wipe tower. First layer is 0.20 mm. The recommended preliminary profile is one plate at 0.20 mm for every part on each printer. The mixed-height alternative uses shell and caps at 0.20 mm, back and feet at 0.28 mm on a second plate.

| Printer | Load profiles in this order | Approximate speed limits, mm/s |
|---|---|---|
| P1S/P2S estimate | `base_coreone.ini`, `printer_p1s.ini`, `meebo_common.ini` | Outer 200, perimeter 300, infill 270, travel 500; PLA 21 mm³/s |
| Core One | `base_coreone.ini`, `meebo_common.ini` | Outer/perimeter 170, infill 200, travel 350; PLA 15 mm³/s |
| MK4S | `base_mk4s.ini`, `meebo_common.ini` | Outer/perimeter 170, infill 200, travel 300; PLA 15 mm³/s |

P1S uses an additional `--layer-gcode 'G92 E0'` override to satisfy relative extrusion validation. Its profile approximates Bambu motion limits in PrusaSlicer; these G-code files are for estimation and are not Bambu-ready jobs. P2S is treated as the same bed/profile approximation, not separately calibrated.

The preliminary set fits one 256 × 256 mm P1S bed, one 250 × 220 mm Core One bed, and one 250 × 210 mm MK4S bed. P1S stacks shell and back with small parts beside them. Prusa layouts rotate shell and back 90 degrees, put them side by side, and place caps above and placeholder feet at the right edge. PNGs show rectangular bounding footprints, with 2 mm bed margins and 3 mm part spacing. Packing searches orderings and quarter-turns. A failed search means no rectangular layout was found, not that every polygon arrangement is impossible.

`out/slice_report.json` records inputs and dimensions, CLI commands, per-part numbers, per-plate numbers, serial totals, and parallel totals. Each printer's folder contains the plate PNGs, fixed-position STLs, G-code and CLI logs. Per-part estimates come from separate slices and do not sum exactly to a shared plate because travel, cooling and startup differ.

PrusaSlicer CLI has `--load`, `--export-gcode`, `--center`, `--merge`, and `--info`. There is no `--arrange` option; merge automatically arranges unless `--dont-arrange` is supplied. This script packs meshes explicitly and slices a fixed-position combined STL. No direct per-object layer-height CLI flag exists in this version. The requested mixed-height alternative therefore uses two plates. A project with embedded object settings would require a separate 3MF workflow.

## Preliminary numbers

<!-- FINAL NUMBERS -->

| Printer | All parts 0.20, time / g | Shell + caps 0.20, time / g | Back + feet 0.28, time / g | Two plates serial |
|---|---|---|---|---|
| p1s | 1:56:56 / 91.69 | 1:11:18 / 52.60 | 0:47:44 / 46.14 | 1:59:02 / 98.74 g |
| coreone | 2:19:54 / 91.76 | 1:25:14 / 52.65 | 1:00:27 / 46.19 | 2:25:41 / 98.84 g |
| mk4s | 2:27:32 / 91.77 | 1:31:39 / 52.66 | 1:00:51 / 46.20 | 2:32:30 / 98.86 g |

All preliminary configurations meet the 3.5-hour aim on one printer. The uniform 0.20 mm plate is fastest for these meshes. Increasing the back layer height increases filament here because layer discretization and solid skins change.

| Part | Layer, mm | P1S time / g | Core One time / g | MK4S time / g |
|---|---|---|---|---|
| front_shell | 0.20 | 1:07:13 / 51.30 | 1:20:56 / 51.35 | 1:26:48 / 51.35 |
| back_plate | 0.20 | 0:42:43 / 38.43 | 0:52:42 / 38.48 | 0:53:47 / 38.49 |
| back_plate | 0.28 | 0:45:24 / 45.37 | 0:57:08 / 45.43 | 0:57:57 / 45.43 |
| key_cap_left | 0.20 | 0:02:24 / 0.58 | 0:03:14 / 0.63 | 0:03:07 / 0.64 |
| key_cap_right | 0.20 | 0:02:24 / 0.58 | 0:03:14 / 0.63 | 0:03:07 / 0.64 |
| desk_stand_left | 0.20 | 0:02:47 / 0.40 | 0:03:24 / 0.45 | 0:03:20 / 0.45 |
| desk_stand_left | 0.28 | 0:02:03 / 0.40 | 0:02:41 / 0.45 | 0:02:35 / 0.46 |
| desk_stand_right | 0.20 | 0:02:47 / 0.40 | 0:03:24 / 0.45 | 0:03:20 / 0.45 |
| desk_stand_right | 0.28 | 0:02:03 / 0.40 | 0:02:41 / 0.45 | 0:02:35 / 0.46 |

## Two-printer option

Print shell and caps at 0.20 mm on printer A; print back and feet at 0.28 mm on printer B. With matching machines, elapsed time is the larger of the two plate times above. P1S takes 1:11:18 and 0:47:44; Core One takes 1:25:14 and 1:00:27; MK4S takes 1:31:39 and 1:00:51. With one P1S and one Core One, put shell/caps on the P1S and back/feet on Core One, for an estimated 1:11:18 elapsed and 98.79 g total.
