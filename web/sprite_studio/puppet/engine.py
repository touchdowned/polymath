"""2D cut-out animation engine for Blender.

Each painted pose ("drawing") sits on a fine mesh with a flat skeleton inside it. A frame is one drawing bent to a target
skeleton, or two drawings bent to the SAME in-between skeleton and cross-faded: that is how one painting flows into the next.
Everything is driven by in/anim_spec.json (made by gen_spec.py):
  {canvas:[w,h], anchor:[x,y], drawings:{name:{file, size, anchor, bones:{bone:[hx,hz,tx,tz, reach]}}},
   anims:{name:[ [[drawing, {bone:[hx,hz,tx,tz]}, weight], ...], ... ]}}
Bone coordinates are pixels from the foot anchor, x right, z up.
In Blender: exec this file into a dict g, then g['run'](['idle', ...]) -> out/an_<name>.png (frames left to right, 8 per row).
"""
import bpy, os, math, json
import numpy as np
from mathutils import Matrix, Vector

ROOT = os.path.join(os.path.expanduser('~'), 'Documents', 'polymath-sprites')
CELL = 5
ST = {}


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for im in list(bpy.data.images):
        if im.name.startswith('pp2_') or im.name.startswith('_pp'):
            bpy.data.images.remove(im)


def build():
    spec = json.load(open(os.path.join(ROOT, 'in', 'anim_spec.json')))
    clear()
    sc = bpy.context.scene
    CW, CH = spec['canvas']
    AX, AY = spec['anchor']
    layers = {}
    for name, d in spec['drawings'].items():
        img = bpy.data.images.load(os.path.join(ROOT, 'in', d['file']), check_existing=False)
        img.name = 'pp2_' + name
        img.alpha_mode = 'STRAIGHT'
        W, H = img.size
        ax, ay = d['anchor']
        nx, nz = W // CELL + 1, H // CELL + 1
        xs, ys = np.linspace(0, W, nx), np.linspace(0, H, nz)
        verts = [(x - ax, 0, ay - y) for y in ys for x in xs]
        faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(nz - 1) for i in range(nx - 1)]
        me = bpy.data.meshes.new('drawing_' + name)
        me.from_pydata(verts, [], faces)
        uv = me.uv_layers.new(name='uv')
        for lp in me.loops:
            v = me.vertices[lp.vertex_index].co
            uv.data[lp.index].uv = ((v.x + ax) / W, 1 - (ay - v.z) / H)
        ob = bpy.data.objects.new('drawing_' + name, me)
        sc.collection.objects.link(ob)
        m = bpy.data.materials.new('paint_' + name)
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
        arm = bpy.data.armatures.new('rig_' + name)
        ro = bpy.data.objects.new('rig_' + name, arm)
        sc.collection.objects.link(ro)
        bpy.context.view_layer.objects.active = ro
        bpy.ops.object.mode_set(mode='EDIT')
        for bn, (hx, hz, tx, tz, reach) in d['bones'].items():
            eb = arm.edit_bones.new(bn)
            eb.head, eb.tail = (hx, 0, hz), (tx, 0, tz)
            eb.roll = 0
        bpy.ops.object.mode_set(mode='OBJECT')
        V = np.array([(x, z) for (x, _, z) in verts], np.float32)
        names = list(d['bones'])
        Wt = np.zeros((len(V), len(names)), np.float32)
        for k, bn in enumerate(names):
            hx, hz, tx, tz, reach = d['bones'][bn]
            a, b = np.array([hx, hz], np.float32), np.array([tx, tz], np.float32)
            ab = b - a
            u = np.clip(((V - a) @ ab) / (ab @ ab), 0, 1)
            dist = np.linalg.norm(V - (a + u[:, None] * ab), axis=1) / reach
            Wt[:, k] = 1.0 / (dist + 9.0) ** 4
        top = np.sort(Wt, axis=1)[:, -3][:, None]
        Wt = np.where(Wt >= top, Wt, 0)
        Wt /= Wt.sum(1, keepdims=True)
        for k, bn in enumerate(names):
            vg = ob.vertex_groups.new(name=bn)
            col = Wt[:, k]
            for i in np.nonzero(col > 0.003)[0]:
                vg.add([int(i)], float(col[i]), 'REPLACE')
        md = ob.modifiers.new('rig', 'ARMATURE')
        md.object = ro
        ob.hide_render = True
        layers[name] = (ob, ro)
    cam = bpy.data.cameras.new('cam'); cam.type = 'ORTHO'; cam.ortho_scale = max(CW, CH)
    co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co)
    co.location = (CW / 2 - AX, -500, AY - CH / 2); co.rotation_euler = (math.radians(90), 0, 0); cam.clip_end = 2000
    sc.camera = co
    eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
    sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in eng else 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = CW, CH, 100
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
    ST.update(spec=spec, layers=layers, stamp=os.path.getmtime(os.path.join(ROOT, 'in', 'anim_spec.json')))
    return dict(drawings=list(layers), anims={k: len(v) for k, v in spec['anims'].items()})


def render_one(drawing, pose):
    ob, ro = ST['layers'][drawing]
    for o, _ in ST['layers'].values():
        o.hide_render = True
    ob.hide_render = False
    for bn, (hx, hz, tx, tz) in pose.items():
        b = ro.data.bones[bn]
        h, t = b.head_local, b.tail_local
        r0, r1 = Vector((t.x - h.x, t.z - h.z)), Vector((tx - hx, tz - hz))
        a0, a1 = math.atan2(r0.y, r0.x), math.atan2(r1.y, r1.x)
        Rr = Matrix.Rotation(-a0, 4, 'Y')                      # the bone's rest direction, as a turn from +X
        M = (Matrix.Translation((hx, 0, hz)) @ Matrix.Rotation(-(a1 - a0), 4, 'Y') @ Rr @ Matrix.Diagonal((r1.length / max(1e-6, r0.length), 1, 1, 1)) @ Rr.inverted()
             @ Matrix.Translation((-h.x, 0, -h.z)))
        ro.pose.bones[bn].matrix = M @ b.matrix_local
    bpy.context.view_layer.update()
    sc = bpy.context.scene
    tmp = os.path.join(ROOT, 'out', '_pp.png')
    sc.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(tmp, check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return buf.reshape(h, w, 4)


def run(names=None, cols=8):
    p = os.path.join(ROOT, 'in', 'anim_spec.json')
    if not ST or ST.get('stamp') != os.path.getmtime(p):
        build()
    spec = ST['spec']
    CW, CH = spec['canvas']
    done = {}
    for an, frames in spec['anims'].items():
        if names and an not in names:
            continue
        rows = (len(frames) + cols - 1) // cols
        sheet = np.zeros((rows * CH, min(cols, len(frames)) * CW, 4), np.float32)
        for i, parts in enumerate(frames):
            acc = np.zeros((CH, CW, 4), np.float32)
            for drawing, pose, wgt in parts:
                im = render_one(drawing, pose)
                acc[..., :3] += im[..., :3] * im[..., 3:4] * wgt
                acc[..., 3] += im[..., 3] * wgt
            a = np.maximum(acc[..., 3:4], 1e-6)
            acc[..., :3] = np.where(acc[..., 3:4] > 0, acc[..., :3] / a, 0)
            r, c = divmod(i, cols)
            y0 = (rows - 1 - r) * CH                     # image rows run bottom-up
            sheet[y0:y0 + CH, c * CW:(c + 1) * CW] = acc
        out = bpy.data.images.new('_pp_sheet', sheet.shape[1], sheet.shape[0], alpha=True)
        out.alpha_mode = 'STRAIGHT'
        out.pixels.foreach_set(np.clip(sheet, 0, 1).ravel())
        out.filepath_raw = os.path.join(ROOT, 'out', 'an_%s.png' % an)
        out.file_format = 'PNG'
        out.save()
        bpy.data.images.remove(out)
        done[an] = len(frames)
    return done
