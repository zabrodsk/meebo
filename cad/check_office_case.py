"""Check the exported office enclosure in its assembled coordinate system."""
import math
from itertools import product

import cadquery as cq
import trimesh

import meebo_layout as layout
from check_fit import cqmesh, dist, envelope, vol
from key_cap_v2 import cap
from office_case import BORE_DEPTH, BOSS_RADIUS, CENTRES, DEST, JOINT_Z, SOURCE, cone
from meebo_layout import cyl
from parts import keys, knob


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


def check_insertion(front, hardware, name):
    # The guide places the populated board straight into the face-down shell.
    # A translation can reduce separation by at most the distance moved.
    # Use the measured gap to bound the complete path between samples.
    drop = 0.
    while True:
        t = trimesh.transformations.translation_matrix((0, 0, -drop))
        gap = front.min_distance_single(hardware, transform=t)
        assert gap > .16, f"{name}: {gap:.3f} mm shell clearance at {drop:.2f} mm"
        if drop == 42:
            return
        drop = min(42., drop + gap - .15)


def check_controls(shell):
    for side, button in (("left", "button_a"), ("right", "button_b")):
        x, y = layout.KEYS[side]
        key = cap(x, y)
        switch = keys.envelopes(trimesh.load_mesh(SOURCE / f"reference_placed_{button}.stl"))
        for drop in (0., .5):
            frame = switch["frame"].translate((0, 0, -drop))
            push = switch["push"].translate((0, 0, -drop))
            contact = key.translate((0, 0, -drop))
            assert dist(contact, push) < .01 and vol(contact, push) < .001
            for press in (0., .25, .5):
                pressed = contact.translate((0, 0, -press))
                assert vol(shell, pressed) < .001 and vol(frame, pressed) < .001
                assert dist(pressed, push.translate((0, 0, -press))) < .01
    rotating_cap = knob.envelopes()["cap"]
    for drop in (0., .5, 1.):  # 0.5 mm board settlement plus 0.5 mm knob push
        assert dist(shell, rotating_cap.translate((0, 0, -drop))) > 1


def check_ports(shell, bottom):
    min_gap = math.inf
    for name in ("plug_straight_sweep", "plug_right_angle_sweep", "straight_cable_sweep"):
        sweep = read_step(SOURCE / f"{name}.step")
        for drop in (0., .25, .5, .75):
            plugged = sweep.translate((0, 0, -drop))
            gap = min(dist(plugged, shell), dist(plugged, bottom))
            min_gap = min(gap, min_gap)
            assert gap >= .6, f"{name}: {gap:.3f} mm at {drop:.2f} mm drop"
    return min_gap


def check():
    shell, bottom = (read_step(DEST / f"{n}.step") for n in ("front", "bottom"))
    check_joint(shell, bottom)
    for dx, dy in product((-.2, .2), repeat=2):
        assert vol(shell, bottom.translate((dx, dy, 0))) < .001, (dx, dy)
    front = trimesh.collision.CollisionManager()
    front.add_object("shell", cqmesh(shell))
    tray = trimesh.collision.CollisionManager()
    tray.add_object("bottom", cqmesh(bottom))
    min_boss_gap = math.inf
    for name in (*layout.PLACEMENT, "motherboard"):
        hardware = trimesh.load_mesh(SOURCE / f"reference_placed_{name}.stl")
        check_insertion(front, hardware, name)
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
    check_controls(shell)
    usb_gap = check_ports(shell, bottom)
    print(f"PASS: four screw joints, offset case closure, board insertion, support posts, "
          f"key and knob travel. Minimum post clearance: {min_boss_gap:.2f} mm. "
          f"Minimum USB clearance across tested heights: {usb_gap:.2f} mm.")


if __name__ == "__main__":
    check()
