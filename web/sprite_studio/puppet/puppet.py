"""2D cut-out animation in Blender: a painted pose on a fine mesh, a flat skeleton inside it, posed and rendered frame by frame.

In Blender: exec the file into a dict g, then call g['run']()
Reads  in/pp_<pose>.png  (keyed, transparent), writes  out/pp_<anim>_<n>.png.
Image pixels map 1:1 to Blender units: x right, z up; the camera looks along +Y.
Angles are degrees, positive = clockwise on screen = "forward" for a fighter facing right.
"""
import bpy, os, math
import numpy as np
from mathutils import Matrix, Vector

ROOT = os.path.join(os.path.expanduser('~'), 'Documents', 'polymath-sprites')
CELL = 6          # mesh cell size in pixels

# skeletons, in image pixels (x, y down): name: (head, tail, parent, reach)   reach scales how far the bone's pull extends
RIGS = {
    'idle': {
        'root':   ((277, 450), (277, 420), None, 1),
        'thighL': ((215, 292), (135, 330), 'root', 1), 'shinL': ((135, 330), (105, 420), 'thighL', 1.2),
        'thighR': ((305, 292), (385, 322), 'root', 1), 'shinR': ((385, 322), (425, 415), 'thighR', 1.2),
        'pelvis': ((258, 300), (255, 262), 'root', 1),
        'chest':  ((255, 262), (245, 185), 'pelvis', 1.3),
        'head':   ((300, 175), (318, 130), 'chest', 0.8),
        'hair1':  ((250, 100), (165, 105), 'head', 1.2), 'hair2': ((165, 105), (95, 150), 'hair1', 0.6),
        'braid':  ((300, 185), (322, 222), 'head', 0.5),
        'uarmR':  ((340, 195), (388, 228), 'chest', 0.9), 'handR': ((388, 228), (455, 195), 'uarmR', 1.1),
        'uarmL':  ((155, 165), (85, 225), 'chest', 1.0), 'farmL': ((85, 225), (120, 285), 'uarmL', 0.8),
        'chain':  ((255, 300), (258, 355), 'pelvis', 0.55),
    },
    'punch': {
        'root':   ((281, 452), (281, 420), None, 1),
        'thighL': ((225, 300), (140, 335), 'root', 1), 'shinL': ((140, 335), (105, 420), 'thighL', 1.2),
        'thighR': ((335, 300), (400, 330), 'root', 1), 'shinR': ((400, 330), (445, 420), 'thighR', 1.2),
        'pelvis': ((283, 300), (280, 262), 'root', 1),
        'chest':  ((280, 262), (285, 185), 'pelvis', 1.3),
        'head':   ((300, 165), (322, 128), 'chest', 0.8),
        'hair1':  ((275, 105), (190, 115), 'head', 1.2), 'hair2': ((190, 115), (110, 170), 'hair1', 1.2),
        'uarmR':  ((330, 190), (420, 182), 'chest', 1.0), 'handR': ((420, 182), (520, 176), 'uarmR', 1.1),
        'uarmL':  ((195, 205), (140, 235), 'chest', 0.9), 'farmL': ((140, 235), (110, 262), 'uarmL', 0.8),
        'chain':  ((290, 300), (292, 360), 'pelvis', 0.55),
    },
}
S = math.sin
TAU = math.tau


def idle_frame(i, n=8):
    p = TAU * i / n
    b = S(p)
    return {'pelvis': dict(dz=-2.2 * b, dx=0.8 * S(p - 0.4)), 'chest': dict(rot=1.2 * S(p - 0.3), dz=-1.6 * b),
            'head': dict(rot=1.6 * S(p - 0.9)), 'hair1': dict(rot=-3.0 * S(p - 1.0)), 'hair2': dict(rot=-5.0 * S(p - 1.7)),
            'braid': dict(rot=5.0 * S(p - 1.4)), 'uarmR': dict(rot=-2.2 * S(p - 0.6)), 'handR': dict(rot=-4.5 * S(p - 1.3)),
            'uarmL': dict(rot=1.4 * S(p - 0.5)), 'chain': dict(rot=5.0 * S(p - 1.6))}


# the heavy punch: two wind-up frames bent out of the idle drawing, then the punch drawing overshooting, landing, settling and recoiling
ANIMS = {
    'idle': [('idle', idle_frame(i)) for i in range(8)],
    'punch': [
        ('idle', {'pelvis': dict(dx=-4), 'chest': dict(rot=-4), 'head': dict(rot=2), 'uarmR': dict(rot=10, dx=-6), 'handR': dict(rot=8), 'chain': dict(rot=-6), 'braid': dict(rot=-6)}),
        ('idle', {'pelvis': dict(dx=-8, dz=-3), 'chest': dict(rot=-7), 'head': dict(rot=3), 'uarmR': dict(rot=20, dx=-12), 'handR': dict(rot=14), 'uarmL': dict(rot=-5), 'chain': dict(rot=-10), 'braid': dict(rot=-10)}),
        ('punch', {'pelvis': dict(dx=5), 'chest': dict(rot=4), 'head': dict(rot=-2), 'hair1': dict(rot=-9), 'hair2': dict(rot=-14), 'uarmR': dict(dx=6), 'handR': dict(dx=12, rot=-1.5), 'uarmL': dict(rot=4), 'chain': dict(rot=12)}),
        ('punch', {'hair1': dict(rot=-3), 'hair2': dict(rot=-5), 'chain': dict(rot=5)}),
        ('punch', {'pelvis': dict(dx=-2), 'chest': dict(rot=-1.5), 'hair1': dict(rot=5), 'hair2': dict(rot=9), 'handR': dict(dx=-5), 'chain': dict(rot=-7)}),
        ('punch', {'pelvis': dict(dx=-5), 'chest': dict(rot=-4), 'head': dict(rot=1.5), 'hair1': dict(rot=3), 'hair2': dict(rot=4), 'uarmR': dict(rot=3), 'handR': dict(dx=-12, rot=3), 'chain': dict(rot=-2)}),
    ],
}

ST = {}


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.cameras):
        for d in list(coll):
            if d.users == 0:
                coll.remove(d)


def build(pose):
    clear()
    img = bpy.data.images.load(os.path.join(ROOT, 'in', 'pp_%s.png' % pose), check_existing=False)
    img.alpha_mode = 'STRAIGHT'
    W, H = img.size
    P = lambda q: Vector((q[0], 0, H - q[1]))
    # the drawing on a fine grid
    nx, nz = W // CELL + 1, H // CELL + 1
    xs, zs = np.linspace(0, W, nx), np.linspace(0, H, nz)
    verts = [(x, 0, z) for z in zs for x in xs]
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(nz - 1) for i in range(nx - 1)]
    me = bpy.data.meshes.new('drawing')
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name='uv')
    for lp in me.loops:
        v = me.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (v.x / W, v.z / H)
    ob = bpy.data.objects.new('drawing', me)
    bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new('paint')
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img; tex.interpolation = 'Cubic'; tex.extension = 'CLIP'
    em = nt.nodes.new('ShaderNodeEmission'); tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mix = nt.nodes.new('ShaderNodeMixShader'); out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tex.outputs['Color'], em.inputs['Color']); nt.links.new(tex.outputs['Alpha'], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs[0])
    for k, v in (('blend_method', 'BLEND'), ('surface_render_method', 'BLENDED')):
        try:
            setattr(m, k, v)
        except Exception:
            pass
    me.materials.append(m)
    # the skeleton
    rig = RIGS[pose]
    arm = bpy.data.armatures.new('rig')
    ro = bpy.data.objects.new('rig', arm)
    bpy.context.scene.collection.objects.link(ro)
    bpy.context.view_layer.objects.active = ro
    bpy.ops.object.mode_set(mode='EDIT')
    for name, (h, t, par, reach) in rig.items():
        eb = arm.edit_bones.new(name)
        eb.head, eb.tail = P(h), P(t)
        eb.roll = 0
        if par:
            eb.parent = arm.edit_bones[par]
    bpy.ops.object.mode_set(mode='OBJECT')
    # weights: every vertex listens to the bones it lies nearest, falling off fast with distance
    V = np.array([(x, z) for (x, _, z) in verts], np.float32)
    names = list(rig)
    Wt = np.zeros((len(V), len(names)), np.float32)
    for k, name in enumerate(names):
        h, t, par, reach = rig[name]
        a, b = np.array([h[0], H - h[1]], np.float32), np.array([t[0], H - t[1]], np.float32)
        ab = b - a
        u = np.clip(((V - a) @ ab) / (ab @ ab), 0, 1)
        d = np.linalg.norm(V - (a + u[:, None] * ab), axis=1) / reach
        Wt[:, k] = 1.0 / (d + 10.0) ** 4
    Wt[:, names.index('root')] *= 0.0
    top = np.sort(Wt, axis=1)[:, -3][:, None]
    Wt = np.where(Wt >= top, Wt, 0)
    Wt /= Wt.sum(1, keepdims=True)
    for k, name in enumerate(names):
        vg = ob.vertex_groups.new(name=name)
        col = Wt[:, k]
        for i in np.nonzero(col > 0.003)[0]:
            vg.add([int(i)], float(col[i]), 'REPLACE')
    md = ob.modifiers.new('rig', 'ARMATURE')
    md.object = ro
    # camera and render settings: one image pixel per output pixel, colours passed through untouched
    sc = bpy.context.scene
    cam = bpy.data.cameras.new('cam'); cam.type = 'ORTHO'; cam.ortho_scale = max(W, H)
    co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co)
    co.location = (W / 2, -500, H / 2); co.rotation_euler = (math.radians(90), 0, 0); cam.clip_end = 2000
    sc.camera = co
    eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
    sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in eng else 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.film_transparent = True
    sc.render.use_freestyle = False
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0; sc.view_settings.gamma = 1
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    sc.render.filter_size = 1.0
    try:
        sc.eevee.taa_render_samples = 16
    except Exception:
        pass
    ST.clear()
    ST.update(pose=pose, rig=ro, H=H, W=W, order=names)
    return dict(pose=pose, size=[W, H], verts=len(verts), bones=len(names))


def set_pose(moves):
    """moves: {bone: dict(rot=degrees, dx=, dz= pixels)}. Children follow their parents."""
    ro = ST['rig']
    world = {}
    for name in ST['order']:
        b = ro.data.bones[name]
        mv = moves.get(name, {})
        h = b.head_local
        D = Matrix.Translation(Vector((mv.get('dx', 0), 0, mv.get('dz', 0)))) @ Matrix.Translation(h) @ Matrix.Rotation(math.radians(mv.get('rot', 0)), 4, 'Y') @ Matrix.Translation(-h)
        Wp = world[b.parent.name] if b.parent else Matrix.Identity(4)
        world[name] = Wp @ D
        ro.pose.bones[name].matrix = world[name] @ b.matrix_local
        bpy.context.view_layer.update()


def run(which=None):
    done = []
    for anim, frames in ANIMS.items():
        if which and anim not in which:
            continue
        for i, (pose, moves) in enumerate(frames):
            if ST.get('pose') != pose:
                build(pose)
            set_pose(moves)
            bpy.context.scene.render.filepath = os.path.join(ROOT, 'out', 'pp_%s_%d.png' % (anim, i))
            bpy.ops.render.render(write_still=True)
            done.append('pp_%s_%d.png' % (anim, i))
    return done

# v3
