# Print Meebo for the office

This enclosure fits the Atech Big Kit layout used for Meebo at Junction. Four M3 screws go in from underneath. Brass inserts in the front shell take the threads, and a lip around the bottom keeps the halves aligned. The case measures 156 × 114 × 22.1 mm before the knob and speaker project through the face.

[Download the print kit as a ZIP](https://raw.githubusercontent.com/zabrodsk/meebo/main/cad/office/meebo-office-print.zip)

## What to order

Ask the print shop for **one front, one bottom and two key caps in PETG**. Ask them to install the four brass inserts in the front, supply the four screws listed below and return the two halves loosely assembled. They can check the seam and the screw heads with the empty case. You only need a 2 mm hex key to open it and fit the electronics.

## Parts

| Item | Quantity | Details |
|---|---:|---|
| [Front](front.stl) | 1 | PETG, face down |
| [Bottom](bottom.stl) | 1 | PETG, desk side down |
| [Key cap](key-cap.stl) | 2 | Flat face down. Light filament lets the button LEDs show through. |
| M3 × 12 mm machine screw | 4 | DIN 7991, 90° countersunk socket head, 6 mm head diameter. Length includes the head. |
| M3 heat-set insert | 4 | Brass, 4.6 mm outside diameter, 5.7 mm long. The shell has 4.0 mm pilot holes. [Insert specification](https://cnckitchen.com/s/CNCKitchen_Heat-Set-Insert-Dimensions-and-Design-Guidelines.pdf) |

## Print the case

Use a 0.4 mm nozzle, 0.20 mm layers, four perimeters, 25% infill and your printer's PETG preset. Use the orientation in the STLs, 100% scale in millimetres, with supports off. Each large half needs a 156 × 114 mm footprint plus your slicer's bed margin. On a Prusa MK4S the individual slices total about 115 g and 5 hours for the front, bottom and two keys. The same parts fit the 180 × 180 mm Prusa MINI+ bed when sliced individually. These are slicer estimates.

## Assemble it

1. If the shop installed the inserts, remove the screws and open the case. Otherwise, use a temperature-controlled iron with an M3 insert tip. Press an insert pilot-end first into each of the four corner posts until the brass sits flush with the post. Let the inserts cool and dry-fit the empty case. The bottom lip enters the shell and all four corners should seat by hand.
2. Open the case again. Put the front face down on two soft supports under its edges, with room below for the knob and speaker. Drop the key caps into their openings from the inside, flat side toward the desk.
3. Plug the modules into the Atech board using the table below. Lower the board assembly into the front, controls first. Guide the speaker housing and knob through the face, then check that the USB-C socket lines up with its side opening.
4. Lower the bottom onto the front. Its six support posts face the board. If the seam stays open, lift the bottom and check the modules and caps. The halves should meet before you fit the screws.
5. Start all four screws, then snug opposite corners in turn with the short hex key. Turn Meebo face up, plug in USB-C and check that both keys click and return and that the knob turns and presses freely. To reopen it, unplug USB-C and remove the four screws.

| Atech port | Module |
|---|---|
| 1, 2 | Left and right buttons |
| 3–4 | Display |
| 5–6 | Microphone |
| 7 | Light grid |
| 8 | USB-C |
| 9–10 | Speaker |
| 11 | Temperature and humidity |
| 12 | Leave open for reset access |
| 13–14 | Knob |

## Optional corner sample

A shop dialing in an unfamiliar insert can print the [front corner](test-corner-front.stl) and [bottom corner](test-corner-bottom.stl). The sample uses one extra insert, about 5 g of filament and roughly 20 minutes on the MK4S. The full print order above includes everything needed for the case.

## CAD and software

The populated board clears the shell along the straight insertion path. The digital checks cover both keys and knob travel with the board at its nominal height and 0.5 mm lower. The modeled straight and right-angle USB-C plugs clear the case by at least 0.85 mm at the tested board heights, including a 0.75 mm drop. Both halves seat with 0.2 mm of offset in each horizontal axis. These checks use the repository’s Atech reference geometry. Physical fit and button feel still need confirmation on an assembled office unit.

The [front STEP](front.step) and [bottom STEP](bottom.step) share assembly coordinates. The [CadQuery generator](https://github.com/zabrodsk/meebo/blob/main/cad/office_case.py) uses the committed prototype STEPs. With the [CAD dependencies](https://github.com/zabrodsk/meebo/blob/main/cad/requirements.txt) installed, run `python cad/office_case.py` and `python cad/check_office_case.py` from the repository root.

The [firmware instructions](https://github.com/zabrodsk/meebo/tree/main/firmware) cover flashing the Atech board. The [server instructions](https://github.com/zabrodsk/meebo/tree/main/brain) cover running the meeting software and dashboard.
