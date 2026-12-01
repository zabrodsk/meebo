"""Check the exported office enclosure in its assembled coordinate system."""
import math

import cadquery as cq
import trimesh

import meebo_layout as layout
from check_fit import cqmesh, dist, envelope, vol
from key_cap_v2 import cap
from office_case import BORE_DEPTH, BOSS_RADIUS, CENTRES, DEST, JOINT_Z, SOURCE, cone
from meebo_layout import cyl


def read_step(path):
    return cq.importers.importStep(str(path))


def check_joint(shell, bottom):
    # A DIN 7991 head of 6 mm diameter seats 0.4 mm below the desk surface.
    top_of_head = .4
    tip_z = top_of_head + 12
    assert tip_z > JOINT_Z + 5.7 and JOINT_Z + BORE_DEPTH - tip_z >= 1
    for x, y in CENTRES:
        head = cone(x, y, top_of_head, 3, 1.5, 1.5)
        screw = cyl(x, y, top_of_head + 1.5, 1.5, 10.5).union(head)
        assert vol(bottom, screw) < .001 and vol(shell, screw) < .001
        # Both halves must have a load-bearing annulus at the joint. The
        # insert's specified 4 mm pilot must be open for its full depth.
        ring = cyl(x, y, JOINT_Z - .2, 5, .4).cut(cyl(x, y, JOINT_Z - 1, 2.5, 2))
        for part in (shell, bottom):
            assert abs(vol(part, ring) - ring.val().Volume() / 2) < .001
        assert vol(shell, cyl(x, y, JOINT_Z, 2, BORE_DEPTH)) < .001
    assert vol(shell, bottom) < .001


def check():
    shell, bottom = (read_step(DEST / f"{n}.step") for n in ("front", "bottom"))
    check_joint(shell, bottom)
    tray = trimesh.collision.CollisionManager()
    tray.add_object("bottom", cqmesh(bottom))
    min_boss_gap = math.inf
    for name in (*layout.PLACEMENT, "motherboard"):
        hardware = trimesh.load_mesh(SOURCE / f"reference_placed_{name}.stl")
        bounds = hardware.bounds
        for x, y in CENTRES:
            dx = max(bounds[0, 0] - x, x - bounds[1, 0], 0)
            dy = max(bounds[0, 1] - y, y - bounds[1, 1], 0)
            min_boss_gap = min(min_boss_gap, math.hypot(dx, dy) - BOSS_RADIUS)
        env = envelope(name, hardware)
        assert vol(shell, env) < .001 and vol(bottom, env) < .001, name
        # Use the actual underside here. The knob envelope's rectangular
        # floor fills empty space between the housing and its support post.
        hardware.apply_translation([0, 0, -.48])
        assert not tray.in_collision_single(hardware), f"{name} over the support posts"
    assert min_boss_gap > 2.8
    for x, y in layout.KEYS.values():
        for travel in (0, .5, 1):
            assert vol(shell, cap(x, y).translate((0, 0, -travel))) < .001
    for name in ("plug_straight_sweep", "plug_right_angle_sweep", "straight_cable_sweep"):
        sweep = read_step(SOURCE / f"{name}.step")
        assert min(dist(sweep, shell), dist(sweep, bottom)) >= .49, name
    print(f"PASS: four joints, ten hardware envelopes, lowered hardware, two keys and USB paths. "
          f"Minimum post clearance to hardware bounding boxes: {min_boss_gap:.2f} mm.")


if __name__ == "__main__":
    check()
