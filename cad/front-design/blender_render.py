"""Blender (Cycles) product renders of a Meebo front shell: on a wall, or standing on its
clip-on desk feet. One renderer for the portrait concepts (build_concepts.py) and the
final landscape case (render_final.py).

blender -b --factory-startup -P blender_render.py -- job.json

Job keys
  shell, back            STL paths
  hardware {name: stl}   reference modules (dark plastic; "screen" gets glass)
  caps {name: stl}       separate printed key caps in the body colour (light-filament subsurface)
  glows {name: [stl, hex, strength]}  render-only emitters, shown only when a job has "lit"
  stands [stl]           desk feet, shown only in the desk view
  clips [stl]            edge clips, shown in every view (clip_colour)
  center [x, y]          case centre in mm, in the frame the meshes end up in
  face_out, swap, swap_back   face Z and the two filament-change depths below it (mm)
  colours {a, b}         body / art colour of the two-tone palette
  landscape              turn every mesh board -> landscape (rotate +90 deg about Z, X += 120)
  desk                   optional 4x4 row-major, landscape frame -> table frame (mm, Z0 = table);
                         without it the case is tilted back tilt_deg (18) and dropped onto Z0
  samples, resolution_pct   quality (160, 100)
  jobs [{out, view: front|three_quarter|desk|detail, palette: two_tone|mono|graphite,
         target [x, y] (detail), lit}]

Meshes are imported in mm and scaled to metres. The two-tone shader mimics a filament
change in object space, so it survives the landscape turn and the desk pose: face layers
in colour A, art floors in colour B.
"""
import json, math, sys
import bpy
from mathutils import Vector, Matrix

cfg = json.loads(open(sys.argv[sys.argv.index('--') + 1]).read())
S = .001
LAND = cfg.get('landscape', False)
C = Vector((cfg.get('center', [50, 60])[0] * S, cfg.get('center', [50, 60])[1] * S, 16 * S))
FACE = cfg['face_out'] * S


def hex_rgb(h):
    h = h.lstrip('#')
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in srgb] + [1]


def principled(name, rgb, rough=.55, spec=.35):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = rgb
    b.inputs['Roughness'].default_value = rough
    b.inputs['Specular IOR Level'].default_value = spec
    return m


def layered(name, a, b, z_top, z_bottom):
    """Colour B between z_bottom and z_top (object space, mm), A elsewhere."""
    m = principled(name, a)
    nt = m.node_tree
    tex = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    lt = nt.nodes.new('ShaderNodeMath'); lt.operation = 'LESS_THAN'; lt.inputs[1].default_value = z_top
    gt = nt.nodes.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = z_bottom
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    # Mix has float, vector and colour sockets with the same names; 6/7/2 are the colour ones
    mix.inputs[6].default_value = a; mix.inputs[7].default_value = b
    l = nt.links
    l.new(tex.outputs['Object'], sep.inputs[0])
    l.new(sep.outputs['Z'], lt.inputs[0]); l.new(sep.outputs['Z'], gt.inputs[0])
    l.new(lt.outputs[0], mul.inputs[0]); l.new(gt.outputs[0], mul.inputs[1])
    l.new(mul.outputs[0], mix.inputs[0])
    l.new(mix.outputs[2], nt.nodes['Principled BSDF'].inputs['Base Color'])
    return m


def cap_material(name, rgb):
    m = principled(name, rgb, .5)
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Subsurface Weight'].default_value = 1.0
    b.inputs['Subsurface Scale'].default_value = .0015
    b.inputs['Subsurface Radius'].default_value = (1., .95, .9)
    return m


def emitter(name, rgb, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.remove(nt.nodes['Principled BSDF'])
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = rgb; e.inputs['Strength'].default_value = strength
    nt.links.new(e.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    return m


# board -> landscape: rotate +90 deg about Z, then X += 120 mm (meebo_layout.LAND)
TO_LAND = Matrix.Translation((120 * S, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, 'Z')


def load(path, mat, smooth_angle=None):
    bpy.ops.wm.stl_import(filepath=path, global_scale=S)
    ob = bpy.context.selected_objects[0]
    ob.data.materials.append(mat)
    if smooth_angle:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(smooth_angle))
    if LAND:
        ob.matrix_world = TO_LAND @ ob.matrix_world
    return ob


def look_at(cam, eye, target, up=Vector((0, 1, 0))):
    f = (target - eye).normalized()
    r = f.cross(up).normalized()
    u = r.cross(f)
    cam.matrix_world = Matrix(((r.x, u.x, -f.x, eye.x), (r.y, u.y, -f.y, eye.y),
                               (r.z, u.z, -f.z, eye.z), (0, 0, 0, 1)))


def area(name, loc, size, power, target=C, colour=(1, 1, 1)):
    d = bpy.data.lights.new(name, 'AREA'); d.size = size; d.energy = power; d.color = colour
    o = bpy.data.objects.new(name, d); bpy.context.collection.objects.link(o)
    look_at(o, Vector(loc), target, Vector((0, 0, 1)) if abs(Vector(loc).z - target.z) < 1e-6 else Vector((0, 1, 0)))
    return o


bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
try:
    prefs.compute_device_type = 'METAL'; prefs.get_devices()
    for d in prefs.devices: d.use = True
    scn.cycles.device = 'GPU'
except Exception:
    pass
scn.cycles.samples = cfg.get('samples', 160)
scn.cycles.use_denoising = True
scn.render.resolution_percentage = cfg.get('resolution_pct', 100)
scn.render.film_transparent = False
scn.view_settings.view_transform = 'AgX'
scn.view_settings.look = 'AgX - Medium High Contrast'
scn.world = bpy.data.worlds.new('w'); scn.world.use_nodes = True
bg = scn.world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = hex_rgb('#f2f0ec')

PALETTES = {
    'two_tone': (cfg['colours']['a'], cfg['colours']['b'], '#b9b4ab'),
    'mono': (cfg['colours']['a'], cfg['colours']['a'], '#b9b4ab'),
    'graphite': ('#3a3f43', '#e8673c', '#c4bfb6'),
}
mats = {}
for key, (a, b, wall) in PALETTES.items():
    # object space is the STL's own mm (the importer puts the 0.001 scale on the object)
    mats[key] = {'shell': layered(f'shell_{key}', hex_rgb(a), hex_rgb(b), cfg['face_out'] - cfg['swap'] + .01,
                                  cfg['face_out'] - cfg['swap_back'] - .01),
                 'body': principled(f'back_{key}', hex_rgb(a)), 'cap': cap_material(f'cap_{key}', hex_rgb(a)),
                 'wall': principled(f'wall_{key}', hex_rgb(wall), .9, .2)}

shell = load(cfg['shell'], mats['two_tone']['shell'], 30)
back = load(cfg['back'], mats['two_tone']['body'], 30)
dark = principled('module', hex_rgb('#1b1e20'), .45)
glass = principled('screen', hex_rgb('#0b0d0e'), .12, .6)
hardware = [load(path, glass if name == 'screen' else dark, 35) for name, path in cfg['hardware'].items()]
caps = [load(path, mats['two_tone']['cap'], 30) for path in cfg.get('caps', {}).values()]
glows = [load(path, emitter('glow_' + name, hex_rgb(col), strength))
         for name, (path, col, strength) in cfg.get('glows', {}).items()]
foot_mat = principled('foot', hex_rgb(cfg.get('foot_colour', '#3a3f43')), .6)
stands = [load(p, foot_mat, 30) for p in cfg.get('stands', [])]
clip_mat = principled('clip', hex_rgb(cfg.get('clip_colour', '#3b78b8')), .5)
clips = [load(p, clip_mat, 30) for p in cfg.get('clips', [])]

bpy.ops.mesh.primitive_plane_add(size=1, location=(C.x, C.y, -.0002))
wall = bpy.context.object
wall.data.materials.append(mats['two_tone']['wall'])
bb = [shell.matrix_world @ Vector(c) for c in shell.bound_box]
WIDE = max(v.x for v in bb) - min(v.x for v in bb) > max(v.y for v in bb) - min(v.y for v in bb)  # landscape front frame

LIGHTS = [('key', (C.x - .28, C.y + .34, .42), .32, 38, (1, 1, 1)),
          ('fill', (C.x + .45, C.y - .05, .30), .5, 12, (.96, .97, 1)),
          ('rim', (C.x + .05, C.y + .5, .12), .25, 10, (1, 1, 1))]
lights = [area(n, loc, size, power, colour=col) for n, loc, size, power, col in LIGHTS]


def desk_pose():
    """Landscape frame -> table frame (metres). The job's "desk" matrix (mm) wins; otherwise
    tilt the face back tilt_deg from vertical and drop the lowest visible vertex onto Z0."""
    if 'desk' in cfg:
        M = Matrix(cfg['desk'])
        M.translation = M.translation * S
        return M
    R = Matrix.Rotation(math.radians(90 - cfg.get('tilt_deg', 18.)), 4, 'X')
    z0 = min((R @ o.matrix_world @ v.co).z for o in (shell, back, *stands) for v in o.data.vertices)
    return Matrix.Translation((0, 0, -z0)) @ R


posed = [shell, back, *hardware, *caps, *glows, *stands, *clips, *lights]
rest = {o.name: o.matrix_world.copy() for o in posed}
DESK = desk_pose() if any(j['view'] == 'desk' for j in cfg['jobs']) else Matrix()

cam_d = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cam_d)
bpy.context.collection.objects.link(cam); scn.camera = cam

for job in cfg['jobs']:
    m = mats[job['palette']]
    shell.data.materials[0] = m['shell']; back.data.materials[0] = m['body']; wall.data.materials[0] = m['wall']
    for o in caps:
        o.data.materials[0] = m['cap']
    desk, lit = job['view'] == 'desk', job.get('lit', False)
    for o in posed:
        o.matrix_world = DESK @ rest[o.name] if desk else rest[o.name]
    for o in stands:
        o.hide_render = not desk
    for o in glows:
        o.hide_render = not lit
    # lit: dim the studio so the key LEDs read; the wall stays a soft mid tone
    for o, (_, _, _, power, _) in zip(lights, LIGHTS):
        o.data.energy = power * (.3 if lit else 1)
    bg.inputs['Strength'].default_value = .12 if lit else .35
    scn.view_settings.exposure = -1.9 if not lit else -1.5
    if desk:  # table plane, camera at a seated person's eye line across the table
        D = DESK @ C
        wall.matrix_world = Matrix.Translation((D.x, D.y + .4, 0)) @ Matrix.Diagonal((6, 6, 1, 1))
        cam_d.type = 'PERSP'; cam_d.lens = 125
        scn.render.resolution_x, scn.render.resolution_y = 1600, 1200
        look_at(cam, D + Vector((.24, -.84, .36)), D + Vector((.002, 0, -.006)), Vector((0, 0, 1)))
    else:
        wall.matrix_world = Matrix.Translation((C.x, C.y, -.0002)) @ Matrix.Diagonal((2, 2, 1, 1))
    if desk:
        pass
    elif job['view'] == 'front':
        cam_d.type = 'ORTHO'; cam_d.ortho_scale = .195 if WIDE else .182
        scn.render.resolution_x, scn.render.resolution_y = (1700, 1400) if WIDE else (1400, 1700)
        look_at(cam, Vector((C.x, C.y - .002, .6)), Vector((C.x, C.y - .002, 0)))
    elif job['view'] == 'three_quarter':
        cam_d.type = 'PERSP'; cam_d.lens = 85
        scn.render.resolution_x, scn.render.resolution_y = 1600, 1500
        look_at(cam, C + Vector((.30, -.15, .50)) * .95, C + Vector((.002, -.004, 0)))
    else:  # detail, raking light; default target is the v8 wordmark
        cam_d.type = 'PERSP'; cam_d.lens = 70
        scn.render.resolution_x, scn.render.resolution_y = 1600, 1100
        tx, ty = job.get('target', [60, 112])
        t = Vector((tx * S, ty * S, FACE))
        look_at(cam, t + Vector((.06, -.10, .15)), t)
    scn.render.filepath = job['out']
    bpy.ops.render.render(write_still=True)
    print('wrote', job['out'])
