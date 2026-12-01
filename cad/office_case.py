"""Build the screw-fastened Meebo from the committed prototype STEPs, in mm."""
import shutil
import zipfile
from pathlib import Path

import cadquery as cq
import trimesh

import meebo_layout as layout
from meebo_layout import BACK, CX, CY, FACE_IN, H, RADIUS, SIDE_WALL, W, box, cyl, rrect

SOURCE = Path(__file__).resolve().parent / "out"
DEST = SOURCE.parent / "office"
CENTRES = [(x, y) for x in (-2.5, 92.5) for y in (-8.0, 128.0)]
BOSS_RADIUS = 5.5
JOINT_Z = 5.0
BORE_DEPTH = 8.5
LIP_CLEARANCE = 0.55
LIP_TOP = 4.7


def cone(x, y, z, r_bottom, r_top, height):
    solid = cq.Solid.makeCone(r_bottom, r_top, height, cq.Vector(x, y, z))
    return cq.Workplane("XY").newObject([solid])


def make_shell():
    shell = cq.importers.importStep(str(SOURCE / "front_shell.step"))
    bare, _ = layout.bare_case()
    # Restore the original wall profile across the four slotted snap beams.
    for x in (-14, 95):
        for y in (-17, 103):
            patch = box(x, y, 1, 10, 36, 12.5)
            shell = shell.cut(patch).union(bare.intersect(patch))

    # Replicate the field correction on the prototype. The v2 bottom carries
    # the light and USB stops, and the motherboard needs room to settle.
    for x, y, dx, dy in [(24, 21, 4, 18), (32, 81, 4, 18),
                         (20.4, -1.7, 2.2, 1.4), (25.9, 120.14, 8.2, 1.22)]:
        shell = shell.cut(box(x, y, 14, dx, dy, FACE_IN - 14))

    # The v2 supports let the board sit lower than the original port datum.
    # Carry the extra clearance through the 2 mm wall and flare the outside.
    usb_center_z = layout.USB_Z - .4
    shell = shell.cut(box(22.4, -19, usb_center_z - 5, 15.2, 5, 10))
    flare = (cq.Workplane("XZ", origin=(30, -18.01, usb_center_z)).rect(17.2, 12)
             .workplane(offset=-1.01).rect(15.2, 10).loft())
    shell = shell.cut(flare)

    # Each boss grows from the face and ties into the nearest long wall.
    outline = rrect(CX, CY, W - 1, H - 1, RADIUS - .5, JOINT_Z, FACE_IN - JOINT_Z)
    for x, y in CENTRES:
        side = CX - W / 2 if x < CX else CX + W / 2
        rib = box(min(x, side), y - 2, JOINT_Z, abs(side - x), 4, FACE_IN - JOINT_Z)
        boss = cyl(x, y, JOINT_Z, BOSS_RADIUS, FACE_IN - JOINT_Z + .1)
        boss = boss.union(rib.intersect(outline))
        pilot = cyl(x, y, JOINT_Z - .1, 2.0, BORE_DEPTH + .1)
        entry = cone(x, y, JOINT_Z, 2.35, 2.0, .35)
        shell = shell.union(boss.cut(pilot).cut(entry))
    return shell


def make_bottom():
    # Keep the six field-revised post heights and the two module stops.
    prototype = cq.importers.importStep(str(SOURCE / "bottom_v2/back_plate_v2.step"))
    features = prototype.intersect(rrect(CX, CY, W - 18, H - 18, RADIUS - 9, BACK - .02, 16))
    bottom = rrect(CX, CY, W, H, RADIUS, 0, BACK).faces("<Z").edges().chamfer(.4)
    bottom = bottom.union(features)

    inset = SIDE_WALL + LIP_CLEARANCE
    def rim(offset, z, height):
        return rrect(CX, CY, W - 2 * offset, H - 2 * offset, RADIUS - offset, z, height)
    lip = rim(inset, BACK - .1, LIP_TOP - BACK + .1).cut(rim(inset + 1.6, BACK - .2, 4))
    bottom = bottom.union(lip.faces(">Z").edges().chamfer(.45))
    for x, y in CENTRES:
        pad = cyl(x, y, 0, BOSS_RADIUS, JOINT_Z)
        # 90-degree seat, 6.8 mm mouth, for a 6 mm DIN 7991 head.
        clearance = cyl(x, y, -.1, 1.9, JOINT_Z + .2)
        seat = cone(x, y, -.1, 3.5, 1.9, 1.6)
        bottom = bottom.union(pad).cut(clearance).cut(seat)
    return bottom


def export_print(shape, path, face_down=False):
    if face_down:
        shape = shape.rotate((0, 0, 0), (1, 0, 0), 180)
    bounds = shape.val().BoundingBox()
    shape = shape.translate((-bounds.xmin, -bounds.ymin, -bounds.zmin))
    cq.exporters.export(shape, str(path), tolerance=.03, angularTolerance=.1)


def build():
    shell, bottom = make_shell(), make_bottom()
    coupon = box(-13, -19, -.1, 21, 18, 24)
    for name, shape, flip in [("front", shell, True), ("bottom", bottom, False)]:
        assert len(shape.solids().vals()) == 1 and shape.val().isValid(), name
        cq.exporters.export(shape, str(DEST / f"{name}.step"))
        export_print(shape, DEST / f"{name}.stl", flip)
        export_print(shape.intersect(coupon), DEST / f"test-corner-{name}.stl", flip)
    shutil.copyfile(SOURCE / "key_cap_v2/key_cap_v2_print.stl", DEST / "key-cap.stl")

    for path in DEST.glob("*.stl"):
        mesh = trimesh.load_mesh(path)
        assert mesh.is_volume and mesh.body_count == 1 and abs(mesh.bounds[0, 2]) < .001, path
    overlap = sum(s.Volume() for s in shell.intersect(bottom).solids().vals())
    assert overlap < .001, f"Closed halves overlap by {overlap:.4f} mm3"
    names = ["README.md", "front.stl", "bottom.stl", "key-cap.stl",
             "test-corner-front.stl", "test-corner-bottom.stl", "front.step", "bottom.step"]
    with zipfile.ZipFile(DEST / "meebo-office-print.zip", "w", zipfile.ZIP_DEFLATED) as kit:
        for name in names:
            kit.write(DEST / name, name)
    print("Office case and corner test pieces exported.")


if __name__ == "__main__":
    build()
