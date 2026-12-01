"""PolyMath fighters, built from scratch in Blender.

Run inside Blender (the MCP add-on does this):  exec(open(r'<folder>/in/fighters.py').read(), g := {}); g['build']('ace')
Everything is made here: the skeleton, a sculpted body (metaball muscles fused and remeshed), clothes cut from the
body and pushed out with folds, gear, hair and face. Every sprite frame is posed from the game's own per-frame pose
numbers (in/cells.json, exported from app/fighter.js), so move timing still lines up with the hitboxes.

Frames render as a palette-free "ID image": red = which material, green = which light tone, black = ink line.
web/sprite_studio/blender/colour.py turns that into the game's three colourways, so colours can change without re-rendering.
Units: 1 Blender unit = 1 game pixel. Model space: +Y forward, +Z up, +X the fighter's right (the side nearer the camera).
"""
import bpy, bmesh, math, json, os, time
import numpy as np
from mathutils import Vector, Matrix, Quaternion

ROOT = os.path.join(os.path.expanduser('~'), 'Documents', 'polymath-sprites')
CELLS = json.load(open(os.path.join(ROOT, 'in', 'cells.json')))
ZOOM = CELLS['zoom']
SS = 4                                   # supersampling: render 4x, shrink by majority vote
K = 1                                    # sprite scale: 1 = one sprite pixel per game pixel; 3 = high-res sprites, three per game pixel


def hires(k=3, ss=3):
    """Switch to high-resolution sprites (k sprite pixels per game pixel). Rebuild the fighter afterwards."""
    global K, SS
    K, SS = k, ss
    STATE.clear()
    return dict(K=K, SS=SS)


def cell_size(ch):
    w, h = CELLS['chars'][ch]['frame'][:2]
    return w * K, h * K


# Fighting stances for the high-res pass: low, wide and coiled. Same numbers as the game's poses:
# [lean, head, lead arm (shoulder, elbow), rear arm, lead leg (hip, knee), rear leg, dy, dx, mode]
STANCE = {
    'ace':   [16, 6, 54, 92, 12, 122, 46, -58, -18, -46, 0, 0, 0],
    'jab':   [10, 4, 44, 104, 4, 128, 40, -50, -22, -40, 0, 0, 0],
    'coach': [-3, -9, 86, 8, 8, 14, 18, -16, -14, -6, 0, 0, 0],        # tall and side-on: lead palm out, rear arm loose, chin up
    # wide, deep wrestler's crouch: knees turned out, back hunched, lead hand reaching to grab, rear fist cocked low by the thigh.
    # A 14th entry spreads the limbs sideways: legs / arms = (upper, lower) for the lead limb then the rear one.
    'tank':  [32, 24, 70, 14, -24, 62, 64, -74, -42, -14, 0, 0, 0, dict(legs=(0.3, 0.05, 0.12, 0.1), arms=(0.3, 0.1, 0.5, 0.2))],
    'eum':   [22, 6, 80, 12, -10, 130, 60, -72, -46, -8, 0, 0, 0],     # long lunge: spear hand out, rear fist at the ribs, back leg straight
}
YAW = math.radians(40)                   # how far the fighter turns from profile toward the camera
KEY = Vector((0.45, -0.6, 0.78)).normalized()    # warm key light: above, in front of the fighter, toward the viewer
HEAD_Y = 0.08                            # the skull rides forward of the neck's axis, in head heights
RIM = Vector((-0.85, 0.9, 0.45)).normalized()    # rim light: behind the fighter

# material ids (red channel); colour.py maps them to each colourway
REG = dict(skin=1, top=2, pants=3, accent=4, dark=5, hair=6, eye=7, metal=8, glow=9, top2=10, sole=11, white=12, iris=13, leather=14)

# ------------------------------------------------------------------ designs
# shoulder: shoulder-joint width in heads; mass: muscle size; waist, hip: girth; neck; legs: leg length in heads
DESIGN = {
    'ace':   dict(shoulder=2.2, mass=1.12, chest=1.08, waist=0.92, hip=1.0, neck=1.05, arm=1.08, thigh=1.08, legs=4.1, heads=7.5,
                  hair='spiky', outfit=['vest', 'pants', 'wraps', 'shoes', 'belt', 'headband']),
    'jab':   dict(shoulder=2.05, mass=0.95, chest=0.98, waist=0.85, hip=0.95, neck=0.95, arm=0.95, thigh=0.98, legs=4.15, heads=7.5,
                  hair='swept', outfit=['tank', 'shorts', 'tapehands', 'tapeshins', 'sash']),
    'coach': dict(shoulder=2.45, mass=1.22, chest=1.18, waist=0.95, hip=1.0, neck=1.15, arm=1.15, thigh=1.12, legs=4.2, heads=7.8,
                  hair='crop', hands=('open', 'open'), outfit=['coat', 'pants', 'gauntlets', 'boots', 'collar', 'sash']),
    # Eumenes: a general-scholar. Sleeveless tunic, leather strip skirt, chest harness, one bronze shoulder guard, greaves.
    'eum':   dict(shoulder=2.35, mass=1.18, chest=1.12, waist=0.93, hip=1.0, neck=1.1, arm=1.12, thigh=1.1, legs=4.1, heads=7.8,
                  hair='short', hands=('spear', 'fist'), outfit=['tunic', 'pteruges', 'harness', 'pauldron', 'knucklewraps', 'greaves', 'sandals', 'cloak']),
    'tank':  dict(shoulder=2.95, mass=1.45, chest=1.45, waist=1.35, hip=1.3, neck=1.6, arm=1.45, thigh=1.45, legs=3.95, heads=8.0,
                  hair='mane', head=1.3, traps=1.0, hands=('open', 'fist'), outfit=['exomis', 'cuffs2', 'boots2', 'champbelt', 'drape']),
}
DESIGN['base'] = dict(DESIGN['eum'], hair='short', hands=('fist', 'fist'), outfit=['shorts'])     # the bare template body: used to check hands and feet
HAIRCOL = {'ace': '#1d1410', 'jab': '#e0a040', 'coach': '#2b2228', 'tank': '#6b3418', 'eum': '#3a2a1c', 'base': '#2a2018'}
if 'eum' not in CELLS['chars']:   # until the game has his move data, Eumenes borrows Boss's frames at his own size
    CELLS['chars']['eum'] = dict(body=dict(CELLS['chars']['ace']['body'], h=1.08), frame=[144, 144, 72, 136], frames=CELLS['chars']['ace']['frames'])
CELLS['chars'].setdefault('base', CELLS['chars']['eum'])


def V(*a): return Vector(a)


# ------------------------------------------------------------------ scene
def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.metaballs, bpy.data.armatures, bpy.data.materials, bpy.data.cameras,
                 bpy.data.lights, bpy.data.images, bpy.data.curves, bpy.data.node_groups):
        for d in list(coll):
            if d.users == 0:
                coll.remove(d)


def link(o):
    bpy.context.scene.collection.objects.link(o)
    return o


# ------------------------------------------------------------------ anatomy
# hand proportions, as fractions of the palm length (wrist to knuckles)
FINGER_LEN = (0.8, 0.85, 0.8, 0.64)          # index, middle, ring, little
FINGER_SEGS = (0.46, 0.3, 0.24)              # the three bones of a finger
FINGER_R = (0.1, 0.088, 0.074)               # each bone is slimmer than the last: tapered fingertips
THUMB_SEGS = (0.42, 0.3, 0.25)
# the four combat hands. curl: how far each finger bone has turned toward the palm, in degrees, measured from straight;
# splay: how far the fingers fan apart; wrist: bent back (+) from the forearm; thumb: where its three bones point (d, s, pn)
HANDS = {
    'fist':  dict(curl=(82, 176, 242), splay=0.0, wrist=0, thumb=((0.45, 0.45, 0.77), (0.1, -0.55, 0.83), (-0.05, -0.97, 0.25))),
    'open':  dict(curl=(18, 46, 74), splay=0.2, wrist=14, thumb=((0.45, 0.88, 0.1), (0.6, 0.76, 0.24), (0.72, 0.55, 0.42))),
    'spear': dict(curl=(0, 3, 6), splay=0.0, wrist=0, thumb=((0.82, 0.5, 0.28), (0.95, 0.08, 0.3), (0.96, -0.2, 0.2))),
    'palm':  dict(curl=(-12, -4, 10), splay=0.07, wrist=68, thumb=((0.5, 0.86, 0.05), (0.78, 0.62, 0.08), (0.9, 0.42, 0.1))),
}


class Body:
    """Landmarks for one fighter in model space, in pixels."""

    def __init__(self, ch):
        self.ch = ch
        self.hand = {}
        c = CELLS['chars'][ch]
        self.d = D = DESIGN[ch]
        s = c['body']['h'] * ZOOM
        self.s = s
        self.leg_len = 42 * s                      # the game's hip-to-sole length, kept so hitboxes still fit
        self.u = u = self.leg_len / D['legs']      # one head height
        self.H = D['heads'] * u
        hip_z = self.leg_len
        self.z = dict(ankle=0.38 * u, knee=hip_z * 0.5 + 0.12 * u, hip=hip_z, pelvis=hip_z + 0.12 * u,
                      waist=hip_z + 0.75 * u, chest=hip_z + 1.65 * u, shoulder=hip_z + 2.05 * u, neck=hip_z + 2.3 * u)
        top = self.H - (0.1 * u if K > 1 else 0)      # high-res figures carry the head a little lower: a shorter, stronger neck
        self.z['headtop'] = top
        self.z['chin'] = top - 0.98 * u
        self.z['neck'] = min(self.z['neck'], self.z['chin'] - 0.12 * u)
        self.sh = D['shoulder'] * u / 2            # shoulder joint offset from the centre line
        self.hipx = 0.48 * u * D['hip']


def build_armature(B):
    u, z = B.u, B.z
    arm = bpy.data.armatures.new(B.ch + '_rig')
    ob = link(bpy.data.objects.new(B.ch + '_rig', arm))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    E = arm.edit_bones
    bones = {}

    def bone(name, h, t, parent=None, connect=False):
        b = E.new(name)
        b.head, b.tail = Vector(h), Vector(t)
        b.roll = 0
        if parent:
            b.parent = bones[parent]
            b.use_connect = connect
        bones[name] = b
        return b

    bone('pelvis', (0, 0, z['hip']), (0, 0, z['waist']))
    bone('spine1', (0, 0, z['waist']), (0, 0, z['chest']), 'pelvis', True)
    bone('chest', (0, 0, z['chest']), (0, 0, z['neck']), 'spine1', True)
    bone('neck', (0, 0, z['neck']), (0, 0.05 * u, z['chin'] + 0.1 * u), 'chest', True)
    bone('head', (0, 0.05 * u, z['chin'] + 0.1 * u), (0, 0.05 * u, z['headtop']), 'neck', True)
    A = math.radians(45)
    for sd, sx in (('R', 1), ('L', -1)):
        sh = Vector((sx * B.sh, -0.05 * u, z['shoulder']))
        bone('clav.' + sd, (sx * 0.15 * u, 0.1 * u, z['shoulder'] + 0.05 * u), sh, 'chest')
        d = Vector((sx * math.sin(A), 0.06, -math.cos(A))).normalized()
        el = sh + d * 1.5 * u
        wr = el + d * 1.25 * u
        bone('uarm.' + sd, sh, el, 'clav.' + sd, True)
        bone('farm.' + sd, el, wr, 'uarm.' + sd, True)
        bone('hand.' + sd, wr, wr + d * 0.55 * u, 'farm.' + sd, True)
        if K > 1:
            # the hand's own frame: d along the fingers, s along the knuckle row (toward the index finger), pn out of the palm
            hs_ = (Vector((0, 1, 0)) - d * d.y).normalized()
            pn = d.cross(hs_)
            if pn.x * sx > 0:
                pn = -pn
            pn.normalize()
            PL = 0.4 * u * 1.18 * min(1.22, max(1.0, B.d['arm'] * B.d['mass'] * 0.78))     # palm length, wrist to knuckles
            B.hand[sd] = dict(d=d.copy(), s=hs_, pn=pn, PL=PL, wr=wr.copy())
            for i in range(4):                               # 0 index .. 3 little finger; middle finger = 0.85 x palm
                p0 = wr + d * PL + hs_ * (1.5 - i) * 0.215 * PL
                par = 'hand.' + sd
                for k, fr in enumerate(FINGER_SEGS):
                    ln = FINGER_LEN[i] * fr * PL
                    bone('f%d%d.%s' % (i, k, sd), p0, p0 + d * ln, par, k > 0)
                    par = 'f%d%d.%s' % (i, k, sd)
                    p0 = p0 + d * ln
            td = (d * 0.55 + hs_ * 0.83).normalized()
            p0 = wr + d * 0.2 * PL + hs_ * 0.36 * PL + pn * 0.06 * PL
            par = 'hand.' + sd
            for k, ln in enumerate(THUMB_SEGS):
                bone('th%d.%s' % (k, sd), p0, p0 + td * ln * PL, par, k > 0)
                par = 'th%d.%s' % (k, sd)
                p0 = p0 + td * ln * PL
        hp = Vector((sx * B.hipx, 0, z['hip']))
        ld = Vector((sx * 0.06, 0, -1)).normalized()
        kn = hp + ld * (z['hip'] - z['knee'])
        an = Vector((kn.x + sx * 0.06 * u, 0, z['ankle']))
        bone('thigh.' + sd, hp, kn, 'pelvis')
        bone('shin.' + sd, kn, an, 'thigh.' + sd, True)
        bone('foot.' + sd, an, an + Vector((0, 0.75 * u, -0.25 * u)), 'shin.' + sd, True)
        bone('toe.' + sd, an + Vector((0, 0.75 * u, -0.25 * u)), an + Vector((0, 1.08 * u, -0.3 * u)), 'foot.' + sd, True)
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in ob.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    return ob


def build_body_mesh(B, rig):
    """Sculpt the body from metaball muscles, then remesh it into one clean skin."""
    u, z, D = B.u, B.z, B.d
    m, w = D['mass'], D['waist']
    mb = bpy.data.metaballs.new(B.ch + '_meat')
    mb.resolution = mb.render_resolution = max(0.28, 0.035 * u) * (0.6 if K > 1 else 1)
    mb.threshold = 0.6
    ob = link(bpy.data.objects.new(B.ch + '_meat', mb))
    EB = {b.name: b for b in rig.data.bones}

    def blob(c, h, axis=None, kind='ELLIPSOID', stiff=2.0):
        e = mb.elements.new()
        e.type = kind
        e.co = Vector(c)
        e.radius = 2.0
        e.stiffness = stiff
        e.size_x, e.size_y, e.size_z = [max(0.05, x / 1.13) for x in h]
        if axis is not None:
            e.rotation = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
        return e

    def along(bn, t, off=(0, 0, 0), h=(1, 1, 1), stiff=2.0):
        b = EB[bn]
        p = b.head_local.lerp(b.tail_local, t) + Vector(off) * u
        return blob(p, [x * u for x in h], b.tail_local - b.head_local, stiff=stiff)

    U = lambda *a: [x * u for x in a]
    # torso
    blob(V(0, -0.02 * u, z['hip'] + 0.1 * u), U(0.64 * D['hip'], 0.46, 0.5))                           # pelvis
    for sx in (1, -1):
        blob(V(sx * 0.36 * u * D['hip'], -0.3 * u, z['hip'] - 0.02 * u), U(0.34, 0.3, 0.4))             # glutes
        blob(V(sx * 0.5 * u * w, 0.0, z['waist'] - 0.05 * u), U(0.24, 0.34, 0.45))                         # obliques
        blob(V(sx * 0.36 * u * D['chest'], 0.32 * u, z['chest'] + 0.05 * u), U(0.45 * m, 0.27 * m, 0.33 * m))  # pecs
        blob(V(sx * 0.58 * u * D['chest'], -0.12 * u, z['chest'] - 0.25 * u), U(0.33 * m, 0.34, 0.6))     # lats
        blob(V(sx * 0.33 * u * D['neck'], -0.12 * u, z['shoulder'] + 0.12 * u), U(0.34 * m, 0.24, 0.24))  # traps
        blob(V(sx * B.sh, -0.03 * u, z['shoulder'] - 0.02 * u), U(0.39 * m, 0.39 * m, 0.38 * m))           # deltoids
    blob(V(0, 0.08 * u, z['waist']), U(0.58 * w, 0.42 * w, 0.55))                                          # belly
    blob(V(0, 0.0, z['chest']), U(0.8 * D['chest'], 0.52 * D['chest'], 0.68))                             # ribcage
    blob(V(0, -0.22 * u, z['chest'] + 0.25 * u), U(0.62 * m, 0.3, 0.42))                                   # upper back
    if m >= 1.0:   # ab blocks on the fit fighters
        for row in range(3):
            for sx in (1, -1):
                blob(V(sx * 0.15 * u, 0.4 * u * w, z['waist'] - 0.15 * u + row * 0.27 * u), U(0.13, 0.09, 0.11), stiff=3)
    # neck and head. `hs` scales the whole head about the chin; `traps` builds the slope from the shoulders up to the ears
    hs, tr = D.get('head', 1.0), D.get('traps', 0.35)
    uh = u * hs
    UH = lambda *a: [x * uh for x in a]
    chin = z['chin']
    if K == 1:
        blob(V(0, -0.02 * u, (z['neck'] + chin) / 2 + 0.05 * u), U(0.27 * D['neck'], 0.28 * D['neck'], 0.42))
    else:
        # the neck is a column that leans forward as it rises: wide where it leaves the shoulders, narrower than the jaw
        # where it meets the skull, and set back so the chin and jaw overhang it
        nw = 0.2 * D['neck'] ** 0.55                         # half-width under the jaw, in head heights
        ny = (HEAD_Y - 0.17) * uh                            # its centre sits behind the ear
        blob(V(0, ny, chin + 0.02 * uh), [nw * uh, nw * 1.05 * uh, 0.36 * uh])
        blob(V(0, -0.07 * u, z['neck'] - 0.02 * u), U(0.25 * D['neck'] ** 0.8, 0.26 * D['neck'] ** 0.8, 0.3))
        blob(V(0, ny + nw * 0.9 * uh, chin - 0.2 * uh), UH(0.05, 0.045, 0.07), stiff=3)      # the Adam's apple
    if K == 1:
        hz = chin + 0.45 * uh
        blob(V(0, -0.04 * uh, hz + 0.08 * uh), UH(0.38, 0.45, 0.43))                                           # cranium
        blob(V(0, 0.1 * uh, chin + 0.2 * uh), UH(0.3, 0.31, 0.24))                                             # jaw
        blob(V(0, 0.3 * uh, chin + 0.07 * uh), UH(0.13, 0.1, 0.1), stiff=3)                                    # chin
        blob(V(0, 0.4 * uh, hz - 0.01 * uh), UH(0.045, 0.07, 0.13), stiff=3)                                   # nose bridge
        blob(V(0, 0.45 * uh, hz - 0.12 * uh), UH(0.06, 0.07, 0.05), stiff=3)                                   # nose tip
        blob(V(0, 0.34 * uh, hz + 0.13 * uh), UH(0.31, 0.1, 0.07), stiff=3)                                    # brow ridge
        blob(V(0, 0.37 * uh, chin + 0.2 * uh), UH(0.11, 0.06, 0.035), stiff=3)                                 # upper lip
        blob(V(0, 0.36 * uh, chin + 0.13 * uh), UH(0.09, 0.06, 0.035), stiff=3)                                # lower lip
        for sx in (1, -1):
            blob(V(sx * 0.37 * uh, -0.04 * uh, hz - 0.02 * uh), UH(0.05, 0.09, 0.13), stiff=3)                 # ears
            blob(V(sx * 0.22 * uh, 0.25 * uh, hz - 0.1 * uh), UH(0.12, 0.1, 0.08), stiff=3)                    # cheekbones
            blob(V(sx * 0.24 * uh, 0.08 * uh, chin + 0.12 * uh), UH(0.1, 0.14, 0.12), stiff=3)                 # jaw corners
            blob(V(sx * 0.055 * uh, 0.42 * uh, hz - 0.14 * uh), UH(0.035, 0.04, 0.035), stiff=3)               # nostril wings
            if K > 1:   # deep-set eyes: sockets carved under the brow, and the hollow of the cheek
                e = blob(V(sx * 0.16 * uh, 0.43 * uh, hz + 0.01 * uh), UH(0.1, 0.07, 0.055), stiff=1.5)
                e.use_negative = True
                e = blob(V(sx * 0.25 * uh, 0.3 * uh, chin + 0.22 * uh), UH(0.04, 0.06, 0.1), stiff=1.2)
                e.use_negative = True
        if K > 1:
            e = blob(V(0, 0.44 * uh, chin + 0.165 * uh), UH(0.1, 0.05, 0.012), stiff=1.5)                      # the line of the mouth
            e.use_negative = True
    else:
        # the head is sculpted separately (head_mesh); here just the base of the skull and the two neck muscles
        # that run from behind each ear down to the collar bones
        for sx in (1, -1):
            a0, a1 = V(sx * 0.25 * uh, (HEAD_Y - 0.17) * uh, chin + 0.26 * uh), V(sx * 0.1 * u, 0.17 * u, z['neck'] - 0.08 * u)
            blob((a0 + a1) / 2, [0.07 * u * D['neck'], 0.07 * u * D['neck'], (a1 - a0).length / 2], a1 - a0, stiff=2.5)
    # arms
    a = D['arm'] * m
    for sd in ('R', 'L'):
        along('uarm.' + sd, 0.55, (0, 0.13, 0), (0.25 * a, 0.28 * a, 0.5))          # biceps
        along('uarm.' + sd, 0.45, (0, -0.12, 0), (0.23 * a, 0.24 * a, 0.58))        # triceps
        j = max(1.0, a * 0.8)   # joints thicken with the muscles so big arms stay one limb, not a string of balloons
        along('uarm.' + sd, 0.98, (0, 0, 0), (0.16 * j, 0.16 * j, 0.2 * j))                     # elbow
        along('uarm.' + sd, 0.8, (0, 0, 0), (0.19 * j, 0.19 * j, 0.3))                         # lower upper arm
        along('farm.' + sd, 0.28, (0, 0.02, 0), (0.23 * a, 0.22 * a, 0.45))          # forearm muscle
        along('farm.' + sd, 0.78, (0, 0, 0), (0.14 * j, 0.13 * j, 0.32))                     # wrist end
        along('farm.' + sd, 0.05, (0, 0, 0), (0.17 * j, 0.17 * j, 0.22))                       # below the elbow
        if K > 1:
            along('hand.' + sd, 0.3, (0, 0, 0), (0.12 * j, 0.15 * j, 0.2), stiff=2.5)   # heel of the hand; fingers are modelled separately
            hf = B.hand[sd]
            for sg in (1, -1):                 # the two knobs of the wrist
                blob(hf['wr'] - hf['d'] * 0.05 * hf['PL'] + hf['s'] * sg * 0.3 * hf['PL'] - hf['pn'] * 0.1 * hf['PL'], [0.09 * hf['PL']] * 3, stiff=3)
        else:
            along('hand.' + sd, 0.42, (0, 0.03, 0), (0.17, 0.22, 0.26), stiff=2.5)      # fist
            along('hand.' + sd, 0.55, (0, 0.17, 0), (0.15, 0.08, 0.2), stiff=3)         # knuckles
    # legs
    t = D['thigh'] * m ** 0.5
    for sd, sx in (('R', 1), ('L', -1)):
        along('thigh.' + sd, 0.38, (0, 0.08, 0), (0.31 * t, 0.34 * t, 0.92))        # quads
        along('thigh.' + sd, 0.8, (-sx * 0.1, 0.1, 0), (0.2 * t, 0.2 * t, 0.28))    # inner quad above the knee
        along('thigh.' + sd, 0.45, (0, -0.12, 0), (0.27 * t, 0.26 * t, 0.8))         # hamstrings
        along('thigh.' + sd, 0.22, (-sx * 0.12, 0, 0), (0.2 * t, 0.24, 0.42))      # adductors
        kj = max(1.0, t * 0.8)
        along('thigh.' + sd, 1.0, (0, 0.03, 0), (0.2 * kj, 0.22 * kj, 0.24))                   # knee
        along('shin.' + sd, 0.3, (0, -0.12, 0), (0.23 * t, 0.26 * t, 0.5))          # calf
        along('shin.' + sd, 0.42, (0, 0.06, 0), (0.15, 0.15, 0.6))                   # shin front
        along('shin.' + sd, 0.7, (0, -0.02, 0), (0.15 * kj, 0.16 * kj, 0.32))                  # lower shin
        along('shin.' + sd, 0.93, (0, 0, 0), (0.14, 0.16, 0.18))                     # ankle
        f = EB['foot.' + sd]
        an = f.head_local
        if K == 1:
            blob(an + V(0, -0.08 * u, -0.17 * u), U(0.15, 0.19, 0.17))                              # heel
            blob(an + V(0, 0.36 * u, -0.2 * u), U(0.18, 0.44, 0.14))                                # foot
            blob(an + V(0, 0.8 * u, -0.26 * u), U(0.17, 0.16, 0.09), stiff=3)                       # toes
        else:
            # a real foot: heel, the outer edge that carries the weight, the high instep running down from the ankle,
            # and the ball. Nothing fills the inner side between heel and ball, so the arch is open.
            booted = any(k in D['outfit'] for k in ('boots', 'boots2', 'shoes'))
            blob(an + V(0, -0.1 * u, -0.21 * u), U(0.15, 0.19, 0.16))                               # heel
            blob(an + V(sx * 0.075 * u, 0.26 * u, -0.305 * u), U(0.085, 0.36, 0.07))                # outer edge
            blob(an + V(-sx * 0.01 * u, 0.24 * u, -0.15 * u), U(0.145, 0.105, 0.36), axis=(0, 0.9, -0.33))   # instep
            blob(an + V(-sx * 0.03 * u, 0.58 * u, -0.3 * u), U(0.2, 0.14, 0.075))                   # ball of the foot
            if not booted:
                blob(an + V(sx * 0.15 * u, -0.03 * u, 0.0), U(0.055, 0.07, 0.075), stiff=3)         # outer ankle bone
                blob(an + V(-sx * 0.14 * u, 0.0, 0.05 * u), U(0.05, 0.065, 0.07), stiff=3)          # inner ankle bone, a little higher
                blob(an + V(0, -0.18 * u, 0.1 * u), U(0.05, 0.05, 0.22), stiff=3)                    # the tendon above the heel
            if booted:
                blob(an + V(0, 0.3 * u, -0.27 * u), U(0.17, 0.4, 0.09))                             # a boot has no arch
                blob(an + V(0, 0.76 * u, -0.27 * u), U(0.18, 0.17, 0.1), stiff=3)                   # toe box
    if K > 1:
        # carve the lines an inker would draw: chest cleft, mid-line of the abs, under the pecs, between the arm and thigh muscles
        def cut(c, h, axis=None):
            e = blob(c, h, axis, stiff=1.2)
            e.use_negative = True
        cut(V(0, 0.5 * u * D['chest'], z['chest'] + 0.08 * u), U(0.035, 0.12, 0.3))
        cut(V(0, 0.46 * u * w, z['waist'] + 0.15 * u), U(0.03, 0.1, 0.5))
        for sx in (1, -1):
            cut(V(sx * 0.36 * u * D['chest'], 0.5 * u * D['chest'], z['chest'] - 0.27 * u * m), U(0.3 * m, 0.1, 0.035))
            cut(V(sx * 0.45 * u * w, 0.3 * u * w, z['waist'] + 0.1 * u), U(0.03, 0.12, 0.42))
        for sd, sx in (('R', 1), ('L', -1)):
            b = EB['uarm.' + sd]
            cut(b.head_local.lerp(b.tail_local, 0.5) + V(sx * 0.27 * u * a, 0, 0), U(0.05, 0.035, 0.42), b.tail_local - b.head_local)
            b = EB['thigh.' + sd]
            cut(b.head_local.lerp(b.tail_local, 0.5) + V(sx * 0.3 * u * t, 0.02 * u, 0), U(0.05, 0.035, 0.7), b.tail_local - b.head_local)
            cut(b.head_local.lerp(b.tail_local, 0.62) + V(sx * 0.1 * u, 0.36 * u * t, 0), U(0.035, 0.05, 0.5), b.tail_local - b.head_local)
    bpy.context.view_layer.update()
    # metaballs -> mesh -> clean voxel remesh -> smooth
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target='MESH')
    body = bpy.context.view_layer.objects.active
    body.name = B.ch + '_body'
    rm = body.modifiers.new('remesh', 'REMESH')
    rm.mode = 'VOXEL'
    rm.voxel_size = max(0.3, 0.042 * u) * (0.55 if K > 1 else 1)
    sm = body.modifiers.new('smooth', 'SMOOTH')
    sm.factor, sm.iterations = (0.5, 7) if K > 1 else (0.6, 4)
    bpy.ops.object.modifier_apply(modifier='remesh')
    bpy.ops.object.modifier_apply(modifier='smooth')
    if K > 1:
        for p in body.data.polygons:
            p.use_smooth = True
    return body


def skin(obj, rig):
    """Bind a mesh to the skeleton with automatic (heat) weights."""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')


def bind_to_bone(obj, rig, bone):
    obj.parent = rig
    vg = obj.vertex_groups.new(name=bone)
    vg.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
    md = obj.modifiers.new('rig', 'ARMATURE')
    md.object = rig


# ------------------------------------------------------------------ clothes, cut from the body and pushed out
def weights(obj):
    """Per vertex: dominant bone name and its weight."""
    names = {g.index: g.name for g in obj.vertex_groups}
    dom, dw = [], []
    for v in obj.data.vertices:
        best, bw = '', 0.0
        for g in v.groups:
            if g.weight > bw:
                best, bw = names.get(g.group, ''), g.weight
        dom.append(best)
        dw.append(bw)
    return dom, dw


def shell(body, name, keep, push, region, folds=0.0, fold_axis='Z', rig=None):
    """Copy the body, keep only the vertices `keep(i, co, bone)` accepts, push it out by `push` px along the normals."""
    ob = body.copy()
    ob.data = body.data.copy()
    ob.name = name
    for md in list(ob.modifiers):
        if md.type != 'ARMATURE':
            ob.modifiers.remove(md)
    link(ob)
    dom, _ = weights(body)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    gone = [v for v in bm.verts if not keep(v.index, v.co, dom[v.index])]
    bmesh.ops.delete(bm, geom=gone, context='VERTS')
    bm.normal_update()
    for v in bm.verts:
        n = v.normal
        k = push
        if folds:   # soft fabric folds: ripples running down the cloth, tighter where it bunches
            ph = v.co.x * 1.3 + v.co.y * 0.9 if fold_axis == 'Z' else v.co.z * 1.4
            k += folds * (0.5 + 0.5 * math.sin(ph)) ** 2
        v.co += n * k
    bm.to_mesh(ob.data)
    bm.free()
    mat(ob, region)
    sol = ob.modifiers.new('thick', 'SOLIDIFY')
    sol.thickness = 0.25
    sol.offset = -1
    # keep the armature modifier last-but-one order irrelevant: solidify after deform
    return ob


def ring(name, center, axis, radius, thick, region, rig, bone, segs=24, flat=1.0, oval=(1.0, 1.0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=thick, major_segments=segs, minor_segments=8,
                                     location=center)
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    ob.scale = (oval[0], oval[1], flat)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def ellipsoid(name, center, h, region, rig, bone, axis=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, location=center)
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.scale = h
    if axis is not None:
        ob.rotation_mode = 'QUATERNION'
        ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def slab(name, center, half, region, rig, bone, yaw=0.0, bevel=0.0):
    """A flat strap or plate: a box, turned about the vertical."""
    bpy.ops.mesh.primitive_cube_add(size=2, location=center)
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.scale = half
    ob.rotation_euler = (0, 0, yaw)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def cone(name, base, tip, r, region, rig, bone):
    d = Vector(tip) - Vector(base)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=r, radius2=0, depth=d.length, location=Vector(base) + d / 2)
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def oriented(name, center, half, X, Y, Z, region, rig, bone):
    """An ellipsoid with all three axes aimed: half = (along X, along Y, along Z)."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, location=(0, 0, 0))
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    M = Matrix((X.normalized(), Y.normalized(), Z.normalized())).transposed().to_4x4()
    ob.matrix_world = Matrix.Translation(center) @ M @ Matrix.Diagonal((half[0], half[1], half[2], 1))
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for p in ob.data.polygons:
        p.use_smooth = True
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def tube(name, centres, radii, X, Y, region, rig, wts, segs=14, squash=1.0, tip=0.9):
    """One continuous skinned limb: rings of `segs` points round each centre (wide along X, `squash` times that along Y),
    closed with a rounded tip. wts: per ring, {bone: weight}, so the tube bends smoothly at its joints."""
    n = len(centres)
    axis = (centres[-1] - centres[-2]).normalized()
    cs, rs, ws = list(centres), list(radii), list(wts)
    for a in (35, 62, 80):                       # round the tip off
        ar = math.radians(a)
        cs.append(centres[-1] + axis * radii[-1] * math.sin(ar) * tip)
        rs.append(radii[-1] * math.cos(ar))
        ws.append(wts[-1])
    verts, faces = [], []
    for c, r in zip(cs, rs):
        for k in range(segs):
            a = 2 * math.pi * k / segs
            verts.append(c + X * (r * math.cos(a)) + Y * (r * squash * math.sin(a)))
    for i in range(len(cs) - 1):
        for k in range(segs):
            a, b = i * segs + k, i * segs + (k + 1) % segs
            faces.append((a, b, b + segs, a + segs))
    pole = len(verts)
    verts.append(centres[-1] + axis * radii[-1] * tip)
    last = (len(cs) - 1) * segs
    for k in range(segs):
        faces.append((last + k, last + (k + 1) % segs, pole))
    base = len(verts)
    verts.append(cs[0].copy())
    for k in range(segs):
        faces.append(((k + 1) % segs, k, base))
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.update()
    ob = link(bpy.data.objects.new(name, me))
    mat(ob, region)
    ob.parent = rig
    groups = {}
    for i, w in enumerate(ws + [ws[-1], ws[0]]):
        idx = list(range(i * segs, i * segs + segs)) if i < len(cs) else ([pole] if i == len(cs) else [base])
        for bn, wt in w.items():
            if wt <= 0:
                continue
            if bn not in groups:
                groups[bn] = ob.vertex_groups.new(name=bn)
            groups[bn].add(idx, wt, 'REPLACE')
    md = ob.modifiers.new('rig', 'ARMATURE')
    md.object = rig
    return ob


def organic(name, blobs, region, rig, bone, res):
    """A small fused form (a palm, say): oriented ellipsoids (centre, half sizes, X, Y, Z axes) melted into one smooth mesh."""
    mb = bpy.data.metaballs.new(name + '_mb')
    mb.resolution = mb.render_resolution = res
    mb.threshold = 0.6
    ob = link(bpy.data.objects.new(name + '_mb', mb))
    for c, half, X, Y, Z in blobs:
        e = mb.elements.new()
        e.type = 'ELLIPSOID'
        e.co = c
        e.radius = 2.0
        e.stiffness = 2.0
        e.size_x, e.size_y, e.size_z = [max(0.02, h / 1.13) for h in half]
        e.rotation = Matrix((X.normalized(), Y.normalized(), Z.normalized())).transposed().to_quaternion()
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target='MESH')
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    sm = ob.modifiers.new('smooth', 'SMOOTH')
    sm.factor, sm.iterations = 0.5, 2
    bpy.ops.object.modifier_apply(modifier='smooth')
    ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons))
    ob.data.update()
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def hands(B, rig):
    """One anatomical hand per side, modelled open and straight on its finger bones: a fused palm (heel, the thumb's pad,
    the edge under the little finger, the knuckle row), four tapered fingers and a thumb that bend as continuous skin.
    The pose curls it into a fist, a grab, a spear hand or a palm strike."""
    u, D, O = B.u, B.d, B.d['outfit']
    EB = {b.name: b for b in rig.data.bones}
    wrapped = any(k in O for k in ('tapehands', 'knucklewraps', 'wraps'))
    for sd, sx in (('R', 1), ('L', -1)):
        hf = B.hand[sd]
        d, s, pn, PL, wr = hf['d'], hf['s'], hf['pn'], hf['PL'], hf['wr']
        hand = 'hand.' + sd
        preg = REG['accent'] if wrapped else REG['skin']
        blobs = [(wr + d * 0.52 * PL + pn * 0.02 * PL, (0.43 * PL, 0.16 * PL, 0.56 * PL), s, pn, d),            # the flat of the palm
                 (wr + d * 0.13 * PL, (0.32 * PL, 0.17 * PL, 0.22 * PL), s, pn, d),                             # heel of the hand
                 (wr + d * 0.36 * PL + s * 0.25 * PL + pn * 0.1 * PL, (0.19 * PL, 0.14 * PL, 0.33 * PL), s, pn, d + s * 0.35),   # the thumb's pad
                 (wr + d * 0.42 * PL - s * 0.29 * PL + pn * 0.07 * PL, (0.12 * PL, 0.12 * PL, 0.35 * PL), s, pn, d)]              # the outer edge
        for i in range(4):                                     # the knuckle row along the back of the hand
            wk = (1.0, 1.0, 0.95, 0.84)[i]
            blobs.append((EB['f%d0.%s' % (i, sd)].head_local - pn * 0.07 * PL - d * 0.03 * PL, (0.1 * PL * wk, 0.085 * PL * wk, 0.12 * PL * wk), s, pn, d))
        organic('H_palm.' + sd, blobs, preg, rig, hand, 0.035 * PL)
        for i in range(4):
            wk = (1.0, 1.0, 0.95, 0.84)[i]
            bs = [EB['f%d%d.%s' % (i, k, sd)] for k in range(3)]
            Ls = [(b.tail_local - b.head_local).length for b in bs]
            Lt = sum(Ls)
            base = bs[0].head_local
            r0, r1 = FINGER_R[0] * PL * wk, 0.07 * PL * wk
            j1, j2 = Ls[0], Ls[0] + Ls[1]
            bw = 0.075 * PL
            cs, rs, ws = [], [], []
            nr = 26
            for q in range(nr):
                t = -0.12 * PL + (Lt - r1 * 0.85 + 0.12 * PL) * q / (nr - 1)
                f = max(0.0, t) / Lt
                r = (r0 + (r1 - r0) * f ** 1.15) * (1 + 0.09 * math.exp(-((t - j1) / (0.055 * PL)) ** 2) + 0.07 * math.exp(-((t - j2) / (0.05 * PL)) ** 2))
                cs.append(base + d * t)
                rs.append(r)
                a0 = min(1.0, max(0.0, (t + bw) / (2 * bw)))                 # palm -> first bone, across the knuckle
                a1 = min(1.0, max(0.0, (t - j1 + bw) / (2 * bw)))
                a2 = min(1.0, max(0.0, (t - j2 + bw) / (2 * bw)))
                ws.append({hand: 1 - a0, bs[0].name: a0 * (1 - a1), bs[1].name: a1 * (1 - a2), bs[2].name: a2})
            tube('H_f%d.%s' % (i, sd), cs, rs, s, pn, REG['skin'], rig, ws, segs=14, squash=0.9, tip=0.85)
            # the nail: a plate set into the back of the fingertip
            oriented('H_nail%d.%s' % (i, sd), bs[2].tail_local - d * 0.085 * PL - pn * r1 * 0.72, (r1 * 0.72, 0.012 * PL, 0.07 * PL), s, pn, d, REG['skin'], rig, bs[2].name)
        tb = [EB['th%d.%s' % (k, sd)] for k in range(3)]
        td = (tb[0].tail_local - tb[0].head_local).normalized()
        side = td.cross(pn).normalized()
        Ls = [(b.tail_local - b.head_local).length for b in tb]
        Lt = sum(Ls)
        j1, j2, bw = Ls[0], Ls[0] + Ls[1], 0.07 * PL
        cs, rs, ws = [], [], []
        for q in range(24):
            t = -0.1 * PL + (Lt - 0.08 * PL + 0.1 * PL) * q / 23
            f = max(0.0, t) / Lt
            r = (0.15 + (0.092 - 0.15) * f ** 0.9) * PL * (1 + 0.08 * math.exp(-((t - j2) / (0.06 * PL)) ** 2))
            cs.append(tb[0].head_local + td * t)
            rs.append(r)
            a0 = min(1.0, max(0.0, (t + bw) / (2 * bw)))
            a1 = min(1.0, max(0.0, (t - j1 + bw) / (2 * bw)))
            a2 = min(1.0, max(0.0, (t - j2 + bw) / (2 * bw)))
            ws.append({hand: 1 - a0, tb[0].name: a0 * (1 - a1), tb[1].name: a1 * (1 - a2), tb[2].name: a2})
        tube('H_thumb.' + sd, cs, rs, side, pn, REG['skin'], rig, ws, segs=14, squash=0.9, tip=0.85)
        oriented('H_thumbnail.' + sd, tb[2].tail_local - td * 0.1 * PL - pn * 0.07 * PL, (0.07 * PL, 0.012 * PL, 0.085 * PL), side, pn, td, REG['skin'], rig, tb[2].name)
        if 'knucklewraps' in O:                # a brass band strapped across the knuckles
            oriented('H_kband.' + sd, wr + d * 0.86 * PL - pn * 0.13 * PL, (0.45 * PL, 0.045 * PL, 0.09 * PL), s, pn, d, REG['metal'], rig, hand)


def sole_mesh(name, an, sx, u, thick, region, rig, bone, margin=0.0):
    """A flat sole cut to the footprint: narrow round heel, wide at the ball, rounded toe."""
    from mathutils import geometry
    pts = []
    for cx, cy, rx, ry in ((0.0, -0.1, 0.165, 0.17), (-sx * 0.02, 0.5, 0.21, 0.2), (-sx * 0.035, 0.8, 0.175, 0.17)):
        for k in range(24):
            a = 2 * math.pi * k / 24
            pts.append(Vector((cx * u + (rx * u + margin) * math.cos(a), cy * u + (ry * u + margin) * math.sin(a))))
    hull = [pts[i] for i in geometry.convex_hull_2d(pts)]
    z0 = an.z - 0.38 * u                         # the ground
    n = len(hull)
    verts = [(an.x + p.x, an.y + p.y, z0) for p in hull] + [(an.x + p.x, an.y + p.y, z0 + thick) for p in hull]
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = link(bpy.data.objects.new(name, me))
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def feet(B, rig):
    """Bare feet get five separate toes with nails (the heel, arch, instep and ankle bones are sculpted into the body);
    booted feet get a flat sole cut to the boot, a toe box and creases at the ankle."""
    u, D, O = B.u, B.d, B.d['outfit']
    EB = {b.name: b for b in rig.data.bones}
    for sd, sx in (('R', 1), ('L', -1)):
        an = EB['foot.' + sd].head_local
        if any(k in O for k in ('boots', 'boots2', 'shoes')):
            breg = REG['accent'] if 'shoes' in O else REG['pants'] if 'boots2' in O else REG['dark']
            sole_mesh('sole.' + sd, an, sx, u, 0.055 * u, REG['sole'], rig, 'foot.' + sd, margin=0.012 * u)
            if 'shoes' not in O:
                ellipsoid('toebox.' + sd, an + V(-sx * 0.02 * u, 0.8 * u, -0.25 * u), (0.185 * u, 0.2 * u, 0.115 * u), breg, rig, 'foot.' + sd)
                for q in range(2):             # creases where the leather folds at the ankle
                    ring('crease%d.%s' % (q, sd), an + V(0, 0.06 * u, (0.0 + 0.11 * q) * u), (0, 0.4, 1), 0.21 * u * D['thigh'] ** 0.5, 0.022 * u, breg, rig, 'shin.' + sd, segs=16)
            continue
        # toes: the big toe on the inside, the others stepping back and shrinking toward the little toe
        X, Yv = Vector((1, 0, 0)), Vector((0, 0, 1))
        for i in range(5):
            r = (0.088, 0.061, 0.058, 0.053, 0.047)[i] * u
            ln = (0.275, 0.26, 0.23, 0.195, 0.16)[i] * u
            x = -sx * (0.132 - (0, 0.105, 0.19, 0.265, 0.33)[i]) * u
            y0 = (0.66, 0.67, 0.655, 0.63, 0.59)[i] * u
            cs, rs = [], []
            for q in range(4):                 # the root of the toe, buried in the ball of the foot
                t = q / 4
                cs.append(an + V(x * (0.8 + 0.2 * t), y0 - 0.26 * u + 0.2 * u * t, -0.33 * u + 0.035 * u * t))
                rs.append(r * (0.5 + 0.5 * t))
            for q in range(12):
                t = q / 11
                yy = y0 - 0.06 * u + (ln + 0.06 * u - r * 0.8) * t
                zz = -0.3 * u - 0.035 * u * t ** 2 + (0.012 * u if i else 0.02 * u)        # toes curl down to grip the floor
                cs.append(an + V(x + sx * 0.012 * u * t * (i - 1), yy, zz))                 # and fan very slightly
                rs.append(r * (1.0 - 0.14 * math.sin(math.pi * min(1.0, t * 1.25)) + 0.1 * t ** 3))   # waisted, with a rounded pad at the end
            tube('T_toe%d.%s' % (i, sd), cs, rs, X, Yv, REG['skin'], rig, [{'toe.' + sd: 1.0}] * 16, segs=12, squash=0.82, tip=0.8)
            oriented('T_nail%d.%s' % (i, sd), cs[-1] + V(0, 0.012 * u, r * 0.6), (r * 0.62, r * 0.5, r * 0.3), X, Vector((0, 1, -0.2)), Vector((0, 0.2, 1)), REG['skin'], rig, 'toe.' + sd)


def _frame(xa, ya, za):
    """An axis for ellipsoid(): we only orient the long (Z) axis, so return it."""
    return za


def cloak(B, rig):
    """A torn war cloak pinned at the far shoulder, falling down the back to the knee."""
    u, z = B.u, B.z
    nx, nz = 12, 16
    bm = bmesh.new()
    grid = []
    for ix in range(nx + 1):
        col = []
        fx = ix / nx
        ragged = 0.25 * u * math.sin(ix * 2.3) + 0.18 * u * math.sin(ix * 5.1)
        for iz in range(nz + 1):
            fz = iz / nz
            x = (-1.25 + 1.35 * fx) * u * B.d['shoulder'] / 2.3
            zz = z['shoulder'] + 0.32 * u - fz * (z['shoulder'] - z['knee'] + 0.2 * u + ragged)
            y = -0.42 * u * B.d['chest'] - 1.5 * u * fz ** 1.4 - 0.1 * u * math.sin(fx * 9 + fz * 5) * (0.3 + fz)   # streaming out behind
            zz += 0.9 * u * fz ** 2
            if fz < 0.12:
                y += 0.5 * u * (0.12 - fz) / 0.12            # folds forward over the shoulder
            col.append(bm.verts.new((x, y, zz)))
        grid.append(col)
    for ix in range(nx):
        for iz in range(nz):
            bm.faces.new((grid[ix][iz], grid[ix + 1][iz], grid[ix + 1][iz + 1], grid[ix][iz + 1]))
    me = bpy.data.meshes.new('cloak')
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new('cloak', me))
    ob.data.materials.append(material(REG['top']))
    ob.data.materials.append(material(REG['metal']))
    for p in ob.data.polygons:                                # a gold border down both edges and along the hem
        c = p.center
        p.material_index = 1 if (p.index // nz in (0, nx - 1) or p.index % nz == nz - 1) else 0
        p.use_smooth = True
    sol = ob.modifiers.new('thick', 'SOLIDIFY')
    sol.thickness = 0.35
    bind_to_bone(ob, rig, 'chest')
    ellipsoid('brooch', (-0.75 * u * B.d['shoulder'] / 2.3 * 1.0, 0.18 * u, z['shoulder'] + 0.3 * u), (0.14 * u, 0.1 * u, 0.14 * u), REG['metal'], rig, 'chest')
    return ob


def dress(B, body, rig):
    u, z, D = B.u, B.z, B.d
    O = D['outfit']
    lim = lambda *names: (lambda i, co, b: b.split('.')[0] in names)
    arm_t = lambda co, sd: None
    EB = {b.name: b for b in rig.data.bones}

    def t_on(bn, co):   # 0 at the bone head, 1 at its tail
        b = EB[bn]
        a, c = b.head_local, b.tail_local
        return (co - a).dot(c - a) / max(1e-6, (c - a).length_squared)

    torso = ('pelvis', 'spine1', 'chest', 'clav')
    sideb = lambda b: b.split('.')[1] if '.' in b else ''
    out = []
    if 'vest' in O:      # sleeveless vest, open in a V at the front
        out.append(shell(body, 'vest', lambda i, co, b: (b.split('.')[0] in torso) and z['waist'] - 0.25 * u < co.z < z['neck'] + 0.05 * u
                         and not (co.y > 0.2 * u and abs(co.x) < 0.04 * u + 0.35 * u * max(0, (co.z - z['chest'] + 0.6 * u) / (1.2 * u))),
                         0.35, REG['top'], folds=0.25))
    if 'tank' in O:      # athletic tank top
        out.append(shell(body, 'tanktop', lambda i, co, b: b.split('.')[0] in ('pelvis', 'spine1', 'chest', 'clav', 'thigh') and z['hip'] + 0.25 * u < co.z < z['shoulder'] + 0.15 * u
                         and abs(co.x) < B.sh - 0.05 * u and not (co.z > z['chest'] + 0.3 * u and abs(co.x) > 0.48 * u), 0.22, REG['top']))
    if 'undershirt' in O:
        out.append(shell(body, 'undershirt', lambda i, co, b: (b.split('.')[0] in torso) and z['waist'] - 0.3 * u < co.z < z['neck'] + 0.1 * u, 0.18, REG['top2']))
    if 'coat' in O:      # long open coat: sleeves to the forearm, skirt to the knee, open down the front
        def coat(i, co, b):
            nm = b.split('.')[0]
            if co.y > 0.1 * u and abs(co.x) < (0.62 if K > 1 else 0.38) * u and co.z < z['neck'] + 0.1 * u:   # worn open over a bare chest
                return False
            if nm in torso:
                return co.z > z['hip'] - 0.4 * u
            if nm in ('uarm',):
                return True
            if nm == 'farm':
                return t_on('farm.' + sideb(b), co) < 0.12
            if nm == 'thigh':
                return t_on('thigh.' + sideb(b), co) < 0.72
            return False
        out.append(shell(body, 'coat', coat, 0.75, REG['top'], folds=0.45))
    if 'tunic' in O:     # sleeveless tunic, belted, falling to mid-thigh
        def tunic(i, co, b):
            nm = b.split('.')[0]
            if nm in torso:
                return co.z < z['neck'] - 0.05 * u and not (co.z > z['chest'] + 0.35 * u and abs(co.x) < 0.2 * u and co.y > 0)
            return nm == 'thigh' and t_on('thigh.' + sideb(b), co) < 0.22
        out.append(shell(body, 'tunic', tunic, 0.25, REG['top'], folds=0.3))
    if 'pteruges' in O:  # a skirt of leather strips hanging from a broad war belt, each tipped with a bronze stud
        wz = z['waist'] - 0.2 * u
        ring('warbelt', (0, 0.02 * u, wz), (0, 0, 1), 0.64 * u * D['waist'], 0.15 * u, REG['dark'], rig, 'pelvis', segs=32, flat=2.2)
        ellipsoid('beltboss', (0, 0.8 * u * D['waist'], wz), (0.17 * u, 0.06 * u, 0.17 * u), REG['metal'], rig, 'pelvis')
        n = 14
        for k in range(n):
            ang = (k + 0.5) / n * math.tau
            rx, ry = math.sin(ang) * 0.86 * u * D['hip'], math.cos(ang) * 0.8 * u * D['hip']
            bone = 'pelvis' if ry < -0.2 * u else ('thigh.R' if rx > 0 else 'thigh.L')
            ln = 0.62 * u + 0.08 * u * (k % 2)
            slab('strip%d' % k, (rx, ry + 0.02 * u, wz - 0.2 * u - ln), (0.15 * u, 0.04 * u, ln), REG['dark'], rig, bone, yaw=-ang)
            ellipsoid('striptip%d' % k, (rx * 1.04, ry * 1.04 + 0.02 * u, wz - 0.2 * u - 2 * ln + 0.1 * u), (0.06 * u,) * 3, REG['metal'], rig, bone)
    if 'harness' in O:   # crossed leather straps over the chest with a bronze disc where they meet
        cz = z['chest'] + 0.05 * u
        for sx in (1, -1):
            ring('strap%d' % sx, (0, 0.0, cz), (sx * 0.72, 0.0, 0.7), 0.74 * u * D['chest'], 0.07 * u, REG['dark'], rig, 'chest', segs=32, flat=1.8)
        ellipsoid('disc', (0, 0.6 * u * D['chest'], cz + 0.02 * u), (0.17 * u, 0.06 * u, 0.17 * u), REG['metal'], rig, 'chest')
    if 'pauldron' in O:  # one layered bronze guard on the lead shoulder
        for k in range(3):
            ellipsoid('pauldron%d' % k, (B.sh + 0.1 * u, -0.03 * u, z['shoulder'] + 0.12 * u - k * 0.2 * u),
                      ((0.42 + 0.05 * k) * u * D['mass'], (0.44 + 0.05 * k) * u * D['mass'], 0.2 * u), REG['metal'], rig, 'clav.R' if k == 0 else 'uarm.R')
    if 'singlet' in O:   # wrestling singlet: two straps, striped
        def singlet(i, co, b):
            nm = b.split('.')[0]
            if nm in torso:
                if co.z < z['chest'] - 0.2 * u:
                    return True
                return abs(abs(co.x) - 0.42 * u) < 0.16 * u or co.z < z['chest'] + 0.05 * u and abs(co.x) < 0.6 * u
            if nm == 'thigh':
                return t_on('thigh.' + sideb(b), co) < 0.32
            return False
        sg = shell(body, 'singlet', singlet, 0.2, REG['top'])
        stripe(sg, B, REG['accent'])
        out.append(sg)
    if 'exomis' in O:    # a wrestler's one-shoulder singlet, bordered in a gold Greek key
        NECK = lambda x: z['waist'] + 0.25 * u + (0.75 * u - x) * 0.72        # the neckline climbs from the lead hip to the rear shoulder
        SX0, SX1 = -min(B.sh - 0.08 * u, 0.95 * u), -0.22 * u                  # the strap, between these two lines
        hem = {}
        for sd in ('R', 'L'):
            tb = EB['thigh.' + sd]
            hem[sd] = (tb.head_local, tb.head_local.lerp(tb.tail_local, 0.4).z)

        def exo(i, co, b):
            nm = b.split('.')[0]
            if nm in torso:
                if SX0 < (-co.x) < SX1 and co.z > NECK(SX1) - 0.02 * u:
                    return True
                return co.z < NECK(max((-co.x), SX1)) and (-co.x) > SX0 - 0.3 * u or co.z < z['waist'] + 0.2 * u
            return nm == 'thigh' and co.z > hem[sideb(b)][1]
        sg = shell(body, 'singlet', exo, 0.22, REG['top'], folds=0.22)
        bpy.context.view_layer.objects.active = sg
        sub = sg.modifiers.new('fine', 'SUBSURF')
        sub.levels = sub.render_levels = 1
        sub.subdivision_type = 'SIMPLE'
        bpy.ops.object.modifier_move_to_index(modifier='fine', index=0)
        bpy.ops.object.modifier_apply(modifier='fine')
        sg.data.materials.append(material(REG['accent']))
        Wd, Pd = 0.4 * u, 0.44 * u

        def key(s_, t):
            if t < 0 or t > Wd:
                return False
            bq = t / Wd
            if bq < 0.16 or bq > 0.84:
                return True
            a, bb = (s_ / Pd) % 1.0, (bq - 0.16) / 0.68
            return (a < 0.16 and bb > 0.22) or (bb > 0.78 and a < 0.74) or (0.58 < a < 0.74 and bb > 0.4) or (0.4 < bb < 0.6 and 0.32 < a < 0.74)
        for pl in sg.data.polygons:
            c0_ = pl.center
            c = Vector((-c0_.x, c0_.y, c0_.z))
            on = False
            for sd in ('R', 'L'):
                hd_, hz = hem[sd]
                if c.z < hz + Wd + 0.3 * u and abs(c0_.x - hd_.x) < 0.9 * u and c.z < z['hip']:
                    on = on or key(math.atan2(c.y - hd_.y, c0_.x - hd_.x) * 0.5 * u * D['thigh'], c.z - hz - 0.04 * u)
            if c.z > z['waist'] + 0.2 * u:
                if SX0 < c.x < SX1 and c.z > NECK(SX1):
                    on = on or key(c.z, min(c.x - SX0, SX1 - c.x) * 1.0 if (SX1 - SX0) > 2 * Wd else (c.x - SX0))
                elif c.x >= SX1:
                    on = on or key(c.x * 1.23, (NECK(c.x) - c.z) * 0.81)
            pl.material_index = 1 if on else 0
        out.append(sg)
    if 'champbelt' in O: # a wide flat championship belt: leather, an iron plate at the front with a laurel ring
        zb, hb = z['waist'] - 0.2 * u, 0.26 * u
        out.append(shell(body, 'champbelt', lambda i, co, b: b.split('.')[0] in torso and abs(co.z - zb) < hb, 0.75, REG['leather']))
        for dz in (hb, -hb):
            out.append(shell(body, 'beltrim%d' % (dz > 0), lambda i, co, b, dz=dz: b.split('.')[0] in torso and abs(co.z - zb - dz * 0.92) < 0.05 * u, 1.0, REG['dark']))
        fy = max([v.co.y for v in body.data.vertices if abs(v.co.x) < 0.2 * u and abs(v.co.z - zb) < hb] or [0.8 * u])
        slab('plate', (0, fy + 0.09 * u, zb), (0.42 * u, 0.06 * u, 0.32 * u), REG['metal'], rig, 'pelvis')
        slab('plate2', (0, fy + 0.15 * u, zb), (0.34 * u, 0.03 * u, 0.25 * u), REG['dark'], rig, 'pelvis')
        ring('laurel', (0, fy + 0.19 * u, zb), (0, 1, 0), 0.16 * u, 0.035 * u, REG['accent'], rig, 'pelvis', segs=16)
        ellipsoid('boss', (0, fy + 0.19 * u, zb), (0.07 * u, 0.04 * u, 0.09 * u), REG['metal'], rig, 'pelvis')
        for sx in (1, -1):
            for q in (1, 2):
                xs = sx * (0.42 + 0.3 * q) * u
                ys = max([v.co.y for v in body.data.vertices if abs(v.co.x - xs) < 0.12 * u and abs(v.co.z - zb) < hb] or [0.5 * u])
                ellipsoid('stud%d%d' % (sx, q), (xs, ys + 0.06 * u, zb), (0.06 * u,) * 3, REG['metal'], rig, 'pelvis')
    if 'drape' in O:     # a heavy iron chain slung from hip to hip, sagging across the front
        zb = z['waist'] - 0.5 * u
        n = 13
        for k in range(n):
            a = math.radians(-82 + 164 * k / (n - 1))
            xs = math.sin(a) * 0.86 * u * D['hip']
            ys = max([v.co.y for v in body.data.vertices if abs(v.co.x - xs) < 0.14 * u and abs(v.co.z - zb) < 0.3 * u] or [0.5 * u])
            p = Vector((xs, ys + 0.1 * u, zb - 0.62 * u * math.cos(a) ** 1.4))
            tang = Vector((math.cos(a), 0, 0.62 * 1.4 * math.sin(a) * math.cos(a) ** 0.4)).normalized()
            ax = Vector((0, 1, 0)) if k % 2 == 0 else tang.cross(Vector((0, 1, 0)))
            lk = ring('drape%d' % k, p, ax, 0.15 * u, 0.05 * u, REG['metal'], rig, 'pelvis', segs=12, oval=(1.0, 1.0))
    if 'pants' in O:     # loose trousers gathered at the ankle
        def pants(i, co, b):
            nm = b.split('.')[0]
            if nm in ('thigh',):
                return True
            if nm == 'shin':
                return co.z > z['ankle'] + 0.22 * u
            return nm in ('pelvis',) and co.z < z['waist'] - 0.05 * u
        out.append(shell(body, 'pants', pants, 0.32 if B.ch != 'coach' else 0.25, REG['pants'], folds=0.3))
    if 'shorts' in O:    # loose kickboxing shorts
        def shorts(i, co, b):
            nm = b.split('.')[0]
            if nm == 'thigh':
                return t_on('thigh.' + sideb(b), co) < 0.55
            return nm == 'pelvis' and co.z < z['waist'] - 0.05 * u
        sh = shell(body, 'shorts', shorts, 0.8, REG['pants'], folds=0.5)
        out.append(sh)
    for sd in ('R', 'L'):
        if 'wraps' in O:
            out.append(shell(body, 'wrap.' + sd, lambda i, co, b, sd=sd: b == 'farm.' + sd and t_on('farm.' + sd, co) > 0.35 or b == 'hand.' + sd and t_on('hand.' + sd, co) < 0.3,
                             0.22, REG['accent'], folds=0.18, fold_axis='X'))
        if 'tapehands' in O:
            out.append(shell(body, 'tape.' + sd, lambda i, co, b, sd=sd: b == 'hand.' + sd or b == 'farm.' + sd and t_on('farm.' + sd, co) > 0.78, 0.15, REG['accent']))
        if 'tapeshins' in O:
            out.append(shell(body, 'shintape.' + sd, lambda i, co, b, sd=sd: b == 'shin.' + sd and 0.45 < t_on('shin.' + sd, co) < 1.02, 0.16, REG['accent'], folds=0.15, fold_axis='X'))
        if 'gauntlets' in O:   # armoured forearms with a glowing band
            g = shell(body, 'gauntlet.' + sd, lambda i, co, b, sd=sd: b == 'farm.' + sd and t_on('farm.' + sd, co) > 0.25 or b == 'hand.' + sd and t_on('hand.' + sd, co) < 0.25,
                      0.5, REG['dark'])
            out.append(g)
            fb = EB['farm.' + sd]
            for tt in (0.45, 0.8):
                p = fb.head_local.lerp(fb.tail_local, tt)
                ring('glow.' + sd + str(tt), p, fb.tail_local - fb.head_local, 0.3 * u * D['arm'], 0.1 * u, REG['glow'], rig, 'farm.' + sd, flat=1.4)
        if 'cuffs' in O:       # wrist cuffs with studs
            fb = EB['farm.' + sd]
            p = fb.head_local.lerp(fb.tail_local, 0.78)
            ring('cuff.' + sd, p, fb.tail_local - fb.head_local, 0.24 * u * D['arm'], 0.13 * u, REG['dark'], rig, 'farm.' + sd, flat=2.2)
            for k in range(5):
                ang = k / 5 * math.tau
                ax = (fb.tail_local - fb.head_local).normalized()
                q = ax.orthogonal().normalized()
                q2 = ax.cross(q)
                r0 = (q * math.cos(ang) + q2 * math.sin(ang))
                cone('spike.' + sd + str(k), p + r0 * 0.33 * u * D['arm'], p + r0 * 0.6 * u * D['arm'], 0.07 * u, REG['metal'], rig, 'farm.' + sd)
        if 'cuffs2' in O:      # oversized iron cuffs ringed with long spikes
            fb = EB['farm.' + sd]
            ax = (fb.tail_local - fb.head_local).normalized()
            for tt, rr in ((0.66, 0.31), (0.86, 0.27)):
                ring('cuff.%s%d' % (sd, tt * 100), fb.head_local.lerp(fb.tail_local, tt), ax, rr * u * D['arm'], 0.07 * u, REG['dark'], rig, 'farm.' + sd, flat=1.2)
            p = fb.head_local.lerp(fb.tail_local, 0.76)
            ring('cuff.' + sd, p, ax, 0.27 * u * D['arm'], 0.1 * u, REG['metal'], rig, 'farm.' + sd, flat=3.0)
            q = ax.orthogonal().normalized()
            q2 = ax.cross(q)
            for k in range(6):
                ang = (k + 0.5) / 6 * math.tau
                r0 = q * math.cos(ang) + q2 * math.sin(ang)
                cone('spike.' + sd + str(k), p + r0 * 0.34 * u * D['arm'], p + r0 * 0.66 * u * D['arm'], 0.085 * u, REG['metal'], rig, 'farm.' + sd)
        if 'knucklewraps' in O:
            out.append(shell(body, 'kwrap.' + sd, lambda i, co, b, sd=sd: b == 'hand.' + sd and t_on('hand.' + sd, co) < 0.85 or b == 'farm.' + sd and t_on('farm.' + sd, co) > 0.5,
                             0.18, REG['accent'], folds=0.2, fold_axis='X'))
        if 'greaves' in O:   # bronze shin guards, strapped behind
            sb = EB['shin.' + sd]
            out.append(shell(body, 'greave.' + sd, lambda i, co, b, sd=sd, sb=sb: b == 'shin.' + sd and 0.08 < t_on('shin.' + sd, co) < 0.9 and co.y > sb.head_local.y - 0.08 * u,
                             0.4, REG['metal']))
            for tt in (0.25, 0.7):
                ring('gstrap.' + sd + str(tt), sb.head_local.lerp(sb.tail_local, tt), sb.tail_local - sb.head_local, 0.24 * u * D['thigh'], 0.04 * u, REG['dark'], rig, 'shin.' + sd)
        if 'sandals' in O:
            sole_mesh('sandalsole.' + sd, EB['foot.' + sd].head_local, 1 if sd == 'R' else -1, u, 0.04 * u, REG['dark'], rig, 'foot.' + sd, margin=0.02 * u)
            ring('sstrap2.' + sd, EB['foot.' + sd].head_local + V(0, 0.48 * u, -0.25 * u), (0, 1, 0.25), 0.215 * u, 0.03 * u, REG['dark'], rig, 'foot.' + sd, oval=(1.0, 0.56), flat=1.6)
            ring('sstrap3.' + sd, EB['foot.' + sd].head_local + V(0, 0.2 * u, -0.17 * u), (0, 1, 0.5), 0.2 * u, 0.03 * u, REG['dark'], rig, 'foot.' + sd, oval=(1.0, 0.8), flat=1.6)
            ring('sstrap.' + sd, EB['foot.' + sd].head_local + V(0, 0.02 * u, 0.05 * u), (0, 0.3, 1), 0.2 * u, 0.04 * u, REG['dark'], rig, 'shin.' + sd)
        if 'shoes' in O:
            out.append(shell(body, 'shoe.' + sd, lambda i, co, b, sd=sd: b in ('foot.' + sd, 'toe.' + sd) or b == 'shin.' + sd and co.z < z['ankle'] + 0.1 * u, 0.18, REG['accent']))
        if 'boots' in O or 'boots2' in O:
            out.append(shell(body, 'boot.' + sd, lambda i, co, b, sd=sd: b in ('foot.' + sd, 'toe.' + sd) or b == 'shin.' + sd and t_on('shin.' + sd, co) > (0.34 if 'boots2' in O else 0.7),
                             0.32 if 'boots2' not in O else 0.45, REG['dark'] if 'boots2' not in O else REG['leather'], folds=0.2 if 'boots2' not in O else 0.5, fold_axis='X'))
            if 'boots2' in O:   # laces up the front
                sb = EB['shin.' + sd]
                kj_ = max(1.0, D['thigh'] * D['mass'] ** 0.5 * 0.8)
                for k in range(6):
                    tt = 0.42 + k * 0.095
                    p = sb.head_local.lerp(sb.tail_local, tt) + Vector((0, (0.155 * kj_ + 0.05) * u, 0))
                    ellipsoid('lace.' + sd + str(k), p, (0.11 * u, 0.03 * u, 0.026 * u), REG['dark'], rig, 'shin.' + sd, axis=(0.5 if k % 2 else -0.5, 0, 1))
    if 'belt' in O or 'sash' in O:
        ring('belt', (0, 0.03 * u, z['waist'] - 0.25 * u), (0, 0, 1), 0.62 * u * D['waist'], 0.11 * u, REG['dark'] if 'belt' in O else REG['accent'], rig, 'pelvis', segs=32, flat=1.6)
    if 'liftbelt' in O:
        ring('liftbelt', (0, 0.02 * u, z['waist'] - 0.15 * u), (0, 0, 1), 0.66 * u * D['waist'], 0.17 * u, REG['dark'], rig, 'pelvis', segs=32, flat=2.6)
        ellipsoid('buckle', (0, 0.84 * u * D['waist'], z['waist'] - 0.15 * u), (0.16 * u, 0.06 * u, 0.13 * u), REG['metal'], rig, 'pelvis')
    if 'chain' in O:     # heavy chain looped round the belt
        n = 16
        for k in range(n):
            ang = k / n * math.tau
            p = Vector((math.cos(ang) * 0.74 * u * D['waist'], math.sin(ang) * 0.74 * u * D['waist'] + 0.02 * u, z['waist'] - 0.42 * u - 0.12 * u * (1 + math.sin(ang))))
            ax = Vector((-math.sin(ang), math.cos(ang), 0)) if k % 2 == 0 else Vector((0, 0, 1))
            ring('link%d' % k, p, ax, 0.1 * u, 0.035 * u, REG['metal'], rig, 'pelvis', segs=10)
    if 'chain' in O:     # and a length of it hangs loose down the lead thigh
        for k in range(7):
            p = Vector((0.72 * u * D['waist'], 0.22 * u, z['waist'] - 0.55 * u - k * 0.17 * u))
            ring('hang%d' % k, p, Vector((0, 1, 0)) if k % 2 else Vector((1, 0, 0)), 0.1 * u, 0.035 * u, REG['metal'], rig, 'pelvis' if k < 2 else 'thigh.R', segs=10)
    if 'gauntlets' in O: # six-sided rings of light that float around the forearms
        for sd in ('R', 'L'):
            fb = EB['farm.' + sd]
            for tt, rr in ((0.35, 0.5), (0.8, 0.58)):
                ring('hex.' + sd + str(tt), fb.head_local.lerp(fb.tail_local, tt), fb.tail_local - fb.head_local, rr * u * D['arm'], 0.035 * u, REG['glow'], rig, 'farm.' + sd, segs=6)
    if 'cloak' in O:
        cloak(B, rig)
    if 'collar' in O:    # standing coat collar
        ring('collar', (0, -0.02 * u, z['neck'] + 0.05 * u), (0, 0.25, 1), 0.36 * u * D['neck'], 0.1 * u, REG['top'], rig, 'chest', flat=3.0)
    if 'headband' in O:
        hz = z['chin'] + 0.45 * u
        ring('headband', (0, -0.02 * u, hz + 0.3 * u), (0, -0.35, 1), 0.43 * u, 0.055 * u, REG['accent'], rig, 'head', flat=1.6)
    for ob in out:
        pass
    return out


def stripe(ob, B, region):
    """Bold diagonal bands on the singlet: faces in alternate bands take the accent material."""
    if len(ob.data.materials) < 2:
        ob.data.materials.append(material(region))
    for p in ob.data.polygons:
        c = p.center
        band = int(math.floor((c.z + abs(c.x) * 0.9) / (0.3 * B.u)))   # chevrons pointing down the centre line
        p.material_index = 1 if band % 2 == 0 else 0


# ------------------------------------------------------------------ the head template
# One anatomical head, sculpted from a fine sphere by smooth pushes and pulls, shared by every fighter.
# Proportions, in head heights from the centre of the head (chin at -0.5, crown at +0.5):
#   eyes on the halfway line (+0.02), brow ridge +0.105, hairline about +0.36, nose tip -0.165, its base -0.2,
#   line of the mouth -0.297, crease above the chin -0.385, eyes 0.27 apart, face about five eye-widths wide.
# Per fighter: taper (how much the face narrows to the chin), jaw (square jaw corners), cheek (cheekbones), long (face
# length), slant (how hard the brows and lids angle down to the nose), lid (how far the lids close), nose, brow (ridge),
# snarl (mouth open on clenched teeth), hair_el (height of the hairline at the forehead, in degrees above the eye line).
HEADS = {
    'tank':  dict(taper=0.27, jaw=0.05, cheek=0.016, long=0.98, slant=0.62, lid=0.38, nose=1.15, brow=1.7, snarl=1, hair_el=37),
    'eum':   dict(taper=0.4, jaw=0.026, cheek=0.03, long=1.0, slant=0.36, lid=0.4, nose=1.0, brow=1.0, hair_el=42),
    'coach': dict(taper=0.45, jaw=0.014, cheek=0.034, long=1.06, slant=0.14, lid=0.3, nose=1.1, brow=0.9, hair_el=47),
    'ace':   dict(taper=0.36, jaw=0.03, cheek=0.022, long=1.0, slant=0.42, lid=0.4, nose=1.0, brow=1.1, hair_el=45),
    'jab':   dict(taper=0.42, jaw=0.016, cheek=0.026, long=1.0, slant=0.25, lid=0.3, nose=0.95, brow=0.9, hair_el=46),
}
EYE_X, EYE_Z, EYE_B = 0.135, 0.02, 0.027      # eye centre (side, height) and half the open height of the lids
MOUTH_Z = -0.297
NAPE_T = 197            # where the hair stops at the back of the neck, measured over the top of the head from the eye line


def head_shape(P, hp):
    """P: (n,3) directions on the unit sphere (x to the side, y to the front, z up). Returns the head surface in head
    heights. Smooth pushes build the brow, nose, cheekbones, lips and chin; steep-sided cuts open the eyes and the mouth;
    the underside is cut to a plane that rises from the chin to the back of the jaw, so the jaw has a real lower edge."""
    L = hp['long']
    ux, uy, uz = P[:, 0], P[:, 1], P[:, 2]
    zn = np.clip(-uz, 0, 1)
    sstep = lambda v, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))
    hr = np.sqrt(np.clip(1 - uz ** 2, 1e-9, 1))
    cx, cy = ux / hr, uy / hr                                              # which way round the head, as a unit circle
    # Above the eye line the skull is a dome: a little boxy at the front, so the forehead stands near upright before it
    # rolls back over the top. Below it the head is built slice by slice: each level has its own half-width, its own
    # depth to the front of the face and its own depth to the back of the skull.
    pw = 2.0 + 1.1 * np.clip(cy, 0, 1)
    dome = (1 - np.abs(uz) ** pw) ** (1 / pw)
    Rx = 0.345 * (1 - 0.75 * hp['taper'] * sstep(zn, 0.12, 0.66)) * (1 - 0.58 * sstep(zn, 0.6, 1.0))      # cheek -> corner of the jaw -> chin
    Ryf = 0.405 * (1 - 0.1 * sstep(zn, 0.72, 0.97)) * np.sqrt(1 - 0.5 * np.clip((zn - 0.9) / 0.1, 0, 1) ** 2)   # the face is a near-upright plane; the chin rounds under
    Ryb = 0.45 * (1 - 0.3 * zn)                                            # the skull tucks in toward the neck
    low = uz < 0
    x = np.where(low, cx * Rx, cx * 0.345 * (1 - np.abs(uz) ** 2.3) ** (1 / 2.3))
    y = np.where(low, cy * np.where(cy > 0, Ryf, Ryb), cy * np.where(cy > 0, 0.405, 0.45) * dome)
    z = uz * 0.5 * L
    front = np.clip((y - 0.1) / 0.14, 0, 1)
    front = front * front * (3 - 2 * front)
    g = lambda cx, cz, a, b: np.exp(-((x - cx) / a) ** 2 - ((z - cz) / b) ** 2)                       # a soft mound
    cutout = lambda dx, dz, a, b, p: np.exp(-(((dx / a) ** 2 + (dz / b) ** 2)) ** p)                 # flat floor, steep sides
    d = np.zeros_like(y)
    d += 0.024 * hp.get('brow', 1) * np.exp(-((z - 0.105) / 0.03) ** 2) * np.clip(1 - (np.abs(x) / 0.27) ** 4, 0, 1)   # brow ridge
    d -= 0.008 * g(0, 0.075, 0.03, 0.03)                                                              # the dip between the brows
    for sx in (1, -1):
        d -= 0.05 * g(sx * EYE_X, EYE_Z, 0.078, 0.048)                                                # the orbit
        zc = EYE_Z + sx * 0.25 * hp['slant'] * (x - sx * EYE_X)                                        # lids angle down toward the nose
        d -= 0.03 * cutout(x - sx * EYE_X, z - zc, 0.066, EYE_B * (1 - 0.4 * hp['lid']), 2.5)        # the opening between the lids
        d += 0.012 * g(sx * EYE_X, EYE_Z - 0.045, 0.06, 0.016)                                         # the lower lid's roll
        d += hp['cheek'] * g(sx * 0.22, -0.07, 0.07, 0.05)                                            # cheekbone
        d -= 0.016 * g(sx * 0.19, -0.22, 0.06, 0.08)                                                  # the hollow under it
        d += 0.028 * hp['nose'] * g(sx * 0.052, -0.172, 0.028, 0.024)                                 # wing of the nostril
        d -= 0.012 * g(sx * 0.3, 0.13, 0.05, 0.08)                                                    # temple
        if hp.get('snarl'):                                                                           # the fold from nostril to mouth corner deepens
            ax, az, bx, bz = sx * 0.078, -0.17, sx * 0.14, -0.315
            tt = np.clip(((x - ax) * (bx - ax) + (z - az) * (bz - az)) / ((bx - ax) ** 2 + (bz - az) ** 2), 0, 1)
            dist2 = (x - ax - tt * (bx - ax)) ** 2 + (z - az - tt * (bz - az)) ** 2
            d -= 0.014 * np.exp(-dist2 / 0.011 ** 2)
    t = np.clip((0.06 - z) / 0.23, 0, 1)
    ends = np.where(z < -0.17, np.exp(-((z + 0.17) / 0.02) ** 2), np.where(z > 0.06, np.exp(-((z - 0.06) / 0.05) ** 2), 1.0))
    d += hp['nose'] * (0.016 + 0.11 * t ** 1.2) * np.exp(-(x / (0.03 + 0.028 * t)) ** 2) * ends      # nose: a narrow bridge widening to the tip
    if hp.get('snarl'):                        # lips drawn back off clenched teeth
        d += 0.03 * np.exp(-(x / 0.118) ** 2 - ((z + 0.257) / 0.016) ** 2)                            # upper lip, pulled up
        d += 0.032 * np.exp(-(x / 0.1) ** 2 - ((z + 0.342) / 0.018) ** 2)                             # lower lip, pushed down
        d -= 0.055 * cutout(x, z + 0.2985, 0.104, 0.0275, 2.5)                                        # the open mouth
    else:                                      # mouth shut hard, corners turned down
        d += 0.026 * np.exp(-(x / 0.095) ** 2 - ((z + 0.268) / 0.02) ** 2)                            # upper lip
        d += 0.03 * np.exp(-(x / 0.08) ** 2 - ((z + 0.332) / 0.024) ** 2)                             # lower lip
        d -= 0.03 * cutout(x, z - (MOUTH_Z - 0.02 * (x / 0.1) ** 2), 0.1, 0.0075, 2.0)                # the line between them
    d -= 0.014 * g(0, -0.385, 0.08, 0.018)                                                            # crease above the chin
    d += 0.026 * g(0, -0.44 * L, 0.085, 0.05)                                                         # chin
    y = y + d * front
    side = np.clip(1 - np.abs(y) / 0.25, 0, 1)
    x = x + np.sign(x) * hp['jaw'] * np.exp(-((z + 0.3) / 0.08) ** 2) * side * (np.abs(x) > 0.1)      # square corners of the jaw
    # underside of the jaw: flat under the chin, then rising to the corner of the jaw and on up to the base of the skull;
    # slightly hollow in the middle. Where this plane meets the cheek is the jawline.
    zj = -0.5 * L + 0.65 * np.clip(0.2 - y, 0, None)
    z = np.where(z < zj, zj + 0.03 * np.exp(-(x / 0.1) ** 2) * np.clip((0.15 - y) / 0.2, 0, 1), z)
    return np.stack([x, y - 0.03 + HEAD_Y, z], 1)


def scalp_point(hp, t, s, lift=0.0):
    """A point on (or lifted off) the head. t: degrees over the top of the head, from the eye line at the front (0) to
    the crown (90) and down the back (180); negative t runs down the face to the chin. s: degrees round to the side."""
    tr, sr = math.radians(t), math.radians(s)
    d = np.array([[math.sin(sr), math.cos(sr) * math.cos(tr), math.cos(sr) * math.sin(tr)]], np.float32)
    p = head_shape(d, hp)[0]
    c = np.array([0, HEAD_Y - 0.03, 0.02])
    return Vector((c + (p - c) * (1 + lift)).tolist())


def smooth_normals(ob, angle=35):
    """Shade smooth, keep edges sharper than `angle` crisp, and weight the normals by face area."""
    me = ob.data
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    try:
        me.set_sharp_from_angle(angle=math.radians(angle))
    except Exception:
        try:
            me.use_auto_smooth = True
            me.auto_smooth_angle = math.radians(angle)
        except Exception:
            pass
    me.update()
    try:
        wn = ob.modifiers.new('weighted', 'WEIGHTED_NORMAL')
        wn.keep_sharp = True
        wn.weight = 50
    except Exception:
        pass


_TAPER = {}


TAPERS = {
    'lock': [(0.0, 0.5), (0.25, 1.0), (0.55, 0.8), (0.82, 0.42), (1.0, 0.0)],     # head hair: rooted, fullest a quarter along, drawn to a point
    'chunk': [(0.0, 0.55), (0.18, 1.0), (0.55, 0.92), (0.84, 0.55), (1.0, 0.0)],   # a heavy mane: thick nearly to the end, then a jagged point
    'wisp': [(0.0, 0.3), (0.32, 1.0), (0.62, 0.72), (0.86, 0.34), (1.0, 0.0)],    # beard: thin where it leaves the skin
}


def taper_object(kind='lock'):
    """The taper curve a lock follows along its length (Curve > Geometry > Taper Object)."""
    ob = _TAPER.get(kind)
    try:
        ok = ob is not None and ob.name in bpy.data.objects
    except ReferenceError:
        ok = False
    if ok:
        return ob
    cu = bpy.data.curves.new('taper_' + kind, 'CURVE')
    cu.dimensions = '2D'
    sp = cu.splines.new('BEZIER')
    prof = TAPERS[kind]
    sp.bezier_points.add(len(prof) - 1)
    for bp, (px, py) in zip(sp.bezier_points, prof):
        bp.co = (px, py, 0)
        bp.handle_left_type = bp.handle_right_type = 'AUTO'
    ob = link(bpy.data.objects.new('taper_' + kind, cu))
    ob.hide_render = True
    _TAPER[kind] = ob
    return ob


def strands(name, locks, region, rig, bone, flat=0.55, flat_dir=None, res=8, profile='lock'):
    """Hair as swept, tapered Bezier locks. locks: [(control points in model space, root radius)]. Each lock is a Bezier
    spline bevelled round (bevel_depth) and narrowed by the taper object; the result is pressed flatter against the head
    (flat: thickness as a fraction of width) so locks lie in overlapping layers instead of standing up like ropes."""
    if not locks:
        return None
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.resolution_u = res
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    cu.taper_object = taper_object(profile)
    cu.taper_radius_mode = 'MULTIPLY'
    samples, snorm = [], []
    for pts, r in locks:
        n = len(pts)
        tang = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]) * (0.5 if 0 < i < n - 1 else 1.0) for i in range(n)]
        sp = cu.splines.new('BEZIER')
        sp.bezier_points.add(n - 1)
        for i, bp in enumerate(sp.bezier_points):
            bp.handle_left_type = bp.handle_right_type = 'FREE'
            bp.co = pts[i]
            bp.handle_left = pts[i] - tang[i] / 3
            bp.handle_right = pts[i] + tang[i] / 3
            bp.radius = r
        for i in range(n - 1):                 # the same curve, sampled here so each vertex can find its lock's centre line
            p0, p1, m0, m1 = pts[i], pts[i + 1], tang[i], tang[i + 1]
            for q in range(res):
                a = q / res
                h00, h10, h01, h11 = 2 * a ** 3 - 3 * a ** 2 + 1, a ** 3 - 2 * a ** 2 + a, -2 * a ** 3 + 3 * a ** 2, a ** 3 - a ** 2
                samples.append(p0 * h00 + m0 * h10 + p1 * h01 + m1 * h11)
        samples.append(pts[-1].copy())
    ob = link(bpy.data.objects.new(name, cu))
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target='MESH')
    ob = bpy.context.view_layer.objects.active
    if flat < 1.0:
        from mathutils import kdtree
        kd = kdtree.KDTree(len(samples))
        for i, c in enumerate(samples):
            kd.insert(c, i)
        kd.balance()
        for v in ob.data.vertices:
            c, _, _ = kd.find(v.co)
            nrm = flat_dir(c) if flat_dir else Vector((0, 0, 1))
            off = v.co - c
            v.co = v.co - nrm * off.dot(nrm) * (1 - flat)
    ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons))
    ob.data.update()
    mat(ob, region)
    bind_to_bone(ob, rig, bone)
    return ob


def head_mesh(B, rig, ch):
    """The sculpted head with its eyes, lashes, ears and teeth. Returns what the hair needs to sit on it."""
    z, D = B.z, B.d
    hp = HEADS.get(ch, HEADS['ace'])
    u = B.u * D.get('head', 1.0)
    L = hp['long']
    chin = z['chin']
    cz = chin + 0.5 * u * L
    yoff = HEAD_Y - 0.03
    W = lambda p: Vector((p[0] * u, p[1] * u, cz + p[2] * u))            # head-local -> model space
    bpy.ops.mesh.primitive_uv_sphere_add(segments=320, ring_count=240, location=(0, 0, 0))
    ob = bpy.context.view_layer.objects.active
    ob.name = ch + '_head'
    n = len(ob.data.vertices)
    P = np.empty(n * 3, np.float32)
    ob.data.vertices.foreach_get('co', P)
    P = P.reshape(n, 3)
    H = head_shape(P, hp)
    Wd = np.stack([H[:, 0] * u, H[:, 1] * u, cz + H[:, 2] * u], 1).astype(np.float32)
    ob.data.vertices.foreach_set('co', Wd.ravel())
    ob.data.update()
    mat(ob, REG['skin'])
    bind_to_bone(ob, rig, 'head')
    smooth_normals(ob, 35)

    def surf(xh, zh, tol=0.011):                                         # how far forward the face is at (x, z)
        m = (np.abs(H[:, 0] - xh) < tol) & (np.abs(H[:, 2] - zh) < tol) & (H[:, 1] > yoff + 0.05)
        return float(H[m, 1].max()) if m.any() else yoff + 0.4

    def O(nm, p, half, reg, X=(1, 0, 0), Y=(0, 1, 0), Zax=(0, 0, 1)):
        return oriented(nm, W(p), [k * u for k in half], Vector(X), Vector(Y), Vector(Zax), reg, rig, 'head')

    sl = hp['slant']
    for sx in (1, -1):
        floor = surf(sx * EYE_X, EYE_Z, 0.008)                           # the back of the opening between the lids
        b = EYE_B * (1 - 0.4 * hp['lid'])
        tilt = Vector((1, 0, sx * 0.25 * sl))
        up = Vector((-sx * 0.25 * sl, 0, 1))
        # the eyeball sits inside the socket, behind the lids: only what shows through the opening is seen
        O('white.%d' % sx, (sx * EYE_X, floor - 0.03, EYE_Z), (0.074, 0.036, 0.042), REG['white'])
        O('iris.%d' % sx, (sx * (EYE_X - 0.004), floor + 0.003, EYE_Z), (0.0245, 0.007, 0.0245), REG['iris'])
        O('pupil.%d' % sx, (sx * (EYE_X - 0.004), floor + 0.008, EYE_Z), (0.011, 0.005, 0.011), REG['eye'])
        O('glint.%d' % sx, (sx * (EYE_X - 0.004) - 0.009, floor + 0.012, EYE_Z + 0.008), (0.005, 0.003, 0.005), REG['white'])
        # the upper lashes: a dark band tucked under the edge of the upper lid
        O('lash.%d' % sx, (sx * EYE_X, floor + 0.014, EYE_Z + b - 0.0025), (0.068, 0.012, 0.005), REG['eye'], X=tilt, Zax=up)
        O('lashlow.%d' % sx, (sx * (EYE_X + 0.014), floor + 0.012, EYE_Z - b + 0.001), (0.042, 0.01, 0.002), REG['eye'], X=tilt, Zax=up)
        # nostril
        O('nostril.%d' % sx, (sx * 0.03, surf(sx * 0.03, -0.196, 0.008) + 0.002, -0.196), (0.017, 0.012, 0.007), REG['eye'], X=(1, 0, sx * 0.3), Zax=(-sx * 0.3, 0, 1))
        # ear: from the brow line down to the base of the nose, leaning back, its rim standing off the head at the back
        m = (np.abs(H[:, 2] + 0.045) < 0.02) & (np.abs(H[:, 1] - (yoff - 0.05)) < 0.05)
        wx = float(np.abs(H[m, 0]).max()) if m.any() else 0.34
        ex = Vector((sx, 0.45, 0.1)).normalized()                        # out of the head
        ey = Vector((-sx * 0.42, 1, 0.12)).normalized()                  # ear front-to-back
        ez = ex.cross(ey).normalized() * sx
        ez = ez if ez.z > 0 else -ez
        ec = Vector((sx * (wx + 0.006), yoff - 0.06, -0.045))
        O('ear.%d' % sx, ec, (0.018, 0.055, 0.115), REG['skin'], X=ex, Y=ey, Zax=ez)
        O('earlobe.%d' % sx, ec + Vector((-sx * 0.004, 0.012, -0.098)), (0.015, 0.028, 0.03), REG['skin'], X=ex, Y=ey, Zax=ez)
        O('earfold.%d' % sx, ec + ex * 0.011 + Vector((0, -0.004, 0.006)), (0.009, 0.032, 0.074), REG['skin'], X=ex, Y=ey, Zax=ez)
        O('tragus.%d' % sx, ec + ex * 0.01 + Vector((0, 0.04, -0.018)), (0.01, 0.012, 0.02), REG['skin'], X=ex, Y=ey, Zax=ez)
    if hp.get('snarl'):                        # clenched teeth, set back behind the lips
        floor = surf(0, -0.2985, 0.008)
        O('mouthdark', (0, floor + 0.004, -0.2985), (0.11, 0.012, 0.03), REG['eye'])
        O('teethU', (0, floor + 0.014, -0.2855), (0.092, 0.014, 0.0115), REG['white'])
        O('teethL', (0, floor + 0.012, -0.3125), (0.082, 0.014, 0.0105), REG['white'])
        for q in range(-3, 4):                 # the gaps between the teeth
            if q:
                O('gap%d' % q, (q * 0.0245, floor + 0.0245, -0.2985), (0.0022, 0.004, 0.024), REG['eye'])
    if ch == 'eum':                            # an old sword cut down the cheek
        O('scar', (0.2, surf(0.2, -0.11) + 0.002, -0.11), (0.0055, 0.006, 0.1), REG['eye'], X=(1, 0, -0.42), Zax=(0.42, -0.25, 1))
    return dict(u=u, cz=cz, W=W, O=O, surf=surf, hp=hp, H=H, yoff=yoff)


def face_patch(hd, rig, ch, name, field, push, region):
    """A layer lying on part of the face (the body of a beard, stubble): the head's own surface wherever field(x, y, z) is
    negative, lifted off the skin. Vertices along its edge are slid onto the exact line field = 0, so the edge is a clean
    trimmed curve rather than a staircase of polygons."""
    head = bpy.data.objects[ch + '_head']
    ob = head.copy()
    ob.data = head.data.copy()
    ob.name = name
    link(ob)
    for md in list(ob.modifiers):
        if md.type != 'ARMATURE':
            ob.modifiers.remove(md)
    H, yoff, u, cz = hd['H'], hd['yoff'], hd['u'], hd['cz']
    X, Y, Z = H[:, 0].astype(np.float64), (H[:, 1] - yoff).astype(np.float64), H[:, 2].astype(np.float64)
    F = field(X, Y, Z)
    keep = F < 0
    e = 1e-3
    gx = (field(X + e, Y, Z) - field(X - e, Y, Z)) / (2 * e)
    gz = (field(X, Y, Z + e) - field(X, Y, Z - e)) / (2 * e)
    g2 = np.maximum(gx * gx + gz * gz, 1e-9)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    edge = [v.index for v in bm.verts if keep[v.index] and any(not keep[o.other_vert(v).index] for o in v.link_edges)]
    for k in edge:                       # one step down the slope of the field puts the vertex on the line
        st = np.clip(-F[k] / g2[k], -0.012 / max(1e-6, math.sqrt(g2[k])), 0.012 / max(1e-6, math.sqrt(g2[k])))
        bm.verts[k].co.x += float(gx[k] * st) * u
        bm.verts[k].co.z += float(gz[k] * st) * u
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep[v.index]], context='VERTS')
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * push * u
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons))
    ob.data.update()
    mat(ob, region)
    return ob


def hair2(B, rig, ch, hd):
    """Hair and beard: a smooth scalp layer with a clean hairline, then layers of tapered, overlapping locks."""
    u, W, hp, yoff = hd['u'], hd['W'], hd['hp'], hd['yoff']
    style = B.d['hair']
    el_f = hp.get('hair_el', 45)
    # scalp: the head's own surface inside the hairline, lifted a little. The hairline is one clean loop: the forehead
    # at the front, above the ears at the sides, the nape at the back.
    mid, half = math.radians((el_f + NAPE_T) / 2), math.radians((NAPE_T - el_f) / 2)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=72, location=(0, 0, 0))
    ob = bpy.context.view_layer.objects.active
    ob.name = ch + '_scalp'
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < math.cos(half)], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    n = len(ob.data.vertices)
    P = np.empty(n * 3, np.float32)
    ob.data.vertices.foreach_get('co', P)
    P = P.reshape(n, 3)
    th = mid - math.pi / 2                                    # tip the cap back so its rim follows the hairline
    Rx = np.array([[1, 0, 0], [0, math.cos(th), -math.sin(th)], [0, math.sin(th), math.cos(th)]], np.float32)
    Dr = P @ Rx.T
    c0 = np.array([0, yoff, 0.02], np.float32)
    Hh = c0 + (head_shape(Dr, hp) - c0) * 1.03
    ob.data.vertices.foreach_set('co', np.stack([Hh[:, 0] * u, Hh[:, 1] * u, hd['cz'] + Hh[:, 2] * u], 1).astype(np.float32).ravel())
    ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons))
    ob.data.update()
    mat(ob, REG['hair'])
    bind_to_bone(ob, rig, 'head')
    pole = Vector((0, math.cos(mid), math.sin(mid)))

    def haired(t, s):                                          # is this spot inside the hairline?
        tr, sr = math.radians(t), math.radians(s)
        return Vector((math.sin(sr), math.cos(sr) * math.cos(tr), math.cos(sr) * math.sin(tr))).dot(pole) > math.cos(half) + 0.015

    rnd = np.random.RandomState(sum(ord(c) for c in ch) * 7 + 3)
    S = lambda t, s, lift=0.0: W(scalp_point(hp, t, s, lift))
    hc = W((0, yoff, 0.02))

    def outward(c):                                            # which way "off the head" points at c: locks are pressed flat along it
        d = Vector((c.x - hc.x, c.y - hc.y, max(0.0, c.z - (hc.z + 0.08 * u))))
        return d.normalized() if d.length > 1e-6 else Vector((0, 0, 1))

    J = lambda a: (rnd.rand() - 0.5) * 2 * a
    locks = []
    if style in ('mane', 'crest'):
        # Stumper: a heavy mane raked straight back off a low hairline, falling in thick layered locks past the
        # shoulder blades, wind catching the ends; two locks drop behind each ear onto the shoulders
        back = Vector((0, -1, 0))
        for ri, t0 in enumerate((el_f + 4, el_f + 24, el_f + 46, el_f + 70, el_f + 96, el_f + 122, el_f + 146)):
            nloc = 7 if ri % 2 == 0 else 6
            for i in range(nloc):
                s0 = -74 + 148 * (i + (0.5 if ri % 2 else 0.0)) / (nloc - 0.5) + J(5)
                if not haired(t0, s0):
                    continue
                r0 = S(t0, s0, 0.0)
                nr = outward(r0)
                side = Vector((math.sin(math.radians(s0)), 0, 0))
                Ln = (0.8 + 0.34 * ri + J(0.25)) * u
                p1 = r0 + nr * 0.13 * u + back * 0.1 * u
                p2 = p1 + (nr * 0.55 + back * 0.6 + side * 0.25 + Vector((0, 0, 0.12 - 0.08 * ri))).normalized() * Ln * 0.36
                p3 = p2 + (back * 0.75 + side * 0.55 + Vector((0, 0, -0.1 - 0.13 * ri + J(0.25)))).normalized() * Ln * 0.36
                p4 = p3 + (back * 0.6 + side * (0.3 + J(0.3)) + Vector((0, 0, J(0.7) - 0.25))).normalized() * Ln * 0.3       # the ends flick: a jagged outline
                locks.append(([r0, p1, p2, p3, p4], (0.15 + 0.008 * ri + J(0.02)) * u))
        for sx in (1, -1):                                      # heavy locks that frame the brow and fall in front of the shoulders
            for q in range(3):
                a = S(el_f + 6 + 8 * q, sx * (38 + 16 * q), 0.0)
                locks.append(([a, a + Vector((sx * 0.12 * u, 0.1 * u, 0.08 * u)), W((sx * (0.5 + 0.05 * q), yoff + 0.16 - 0.12 * q, -0.1 - 0.1 * q)),
                               W((sx * (0.6 + 0.08 * q), yoff + 0.12 - 0.16 * q, -0.62 - 0.14 * q)), W((sx * (0.72 + 0.1 * q), yoff + 0.2 - 0.2 * q, -1.0 - 0.2 * q))], 0.11 * u))
    elif style == 'short':
        # Eumenes: short and thick, parted on one side and pushed back off the brow in overlapping locks, the ends tousled;
        # two strands break forward over the forehead
        part = -24
        for ri, t0 in enumerate((el_f + 2, el_f + 14, el_f + 28, el_f + 44, el_f + 62, el_f + 82, el_f + 104, el_f + 126)):
            nloc = 11 if ri < 5 else 9
            for i in range(nloc):
                s0 = -80 + 160 * (i + (0.5 if ri % 2 else 0.0)) / nloc + J(4)          # each row sits in the gaps of the one before
                tq = t0 + J(4)
                if not haired(tq, s0):
                    continue
                away = (1 if s0 > part else -1) * max(0.0, 1 - ri / 3.0)        # the front rows comb away from the parting
                reach = 1.0 + J(0.2)
                pts = [S(tq, s0, 0.02), S(tq + 20 * reach, s0 + away * 9 + J(2), 0.06 + J(0.01)), S(tq + 42 * reach, s0 + away * 17 + J(3), 0.065),
                       S(min(tq + 64 * reach, 208), s0 + away * 22 + J(4), 0.04 + abs(J(0.05)))]
                locks.append((pts, (0.068 + J(0.01)) * u))
        for q, (sa, sb) in enumerate(((-12, 4), (-20, -6))):
            locks.append(([S(el_f + 5, sa, 0.04), S(el_f - 4, sa + 5, 0.075), S(el_f - 13, sb - 2, 0.06), S(el_f - 21 + 4 * q, sb + 3, 0.04)], 0.036 * u))
    else:
        # the rest for now: longer hair combed straight back
        for ri, t0 in enumerate((el_f + 2, el_f + 16, el_f + 32, el_f + 50, el_f + 70, el_f + 92, el_f + 114)):
            for i in range(12):
                s0 = -82 + 164 * i / 11 + J(3)
                if not haired(t0, s0):
                    continue
                locks.append(([S(t0, s0, 0.03), S(t0 + 20, s0 * 1.02, 0.085), S(t0 + 42, s0 * 1.04, 0.085), S(min(t0 + 66, 205), s0 * 1.05, 0.05 + abs(J(0.03)))],
                              (0.055 + J(0.008)) * u))
    mane = style in ('mane', 'crest')
    ho = strands(ch + '_hair', locks, REG['hair'], rig, 'head', flat=0.6 if mane else 0.36, flat_dir=outward, profile='chunk' if mane else 'lock')
    if mane and ho:
        ho.visible_shadow = False        # the mane must not black out the face and shoulders beneath it
    # eyebrows: one tapered lock each, thick by the nose and drawn out to a point
    sl = hp['slant']
    brows = []
    for sx in (1, -1):
        pts = []
        for bx, bz in ((0.032, 0.094 - 0.034 * sl), (0.09, 0.112 - 0.012 * sl), (0.165, 0.121), (0.228, 0.104)):
            pts.append(W((sx * bx, hd['surf'](sx * bx, bz, 0.012) + 0.006, bz)))
        brows.append((pts, 0.016 * u))
    strands(ch + '_brows', brows, REG['hair'], rig, 'head', flat=0.5, flat_dir=lambda c: Vector((0, 1, 0)))
    if ch == 'tank':
        # Stumper's beard: tapered locks rooted along the jaw from ear to ear in two layers, longest at the chin where it
        # splits into two points, and a heavy moustache swept out and down past the corners of the mouth
        # the body of the beard lies on the face with a clean trimmed line across the cheek and round the mouth;
        # the locks grow out of it, so no lock begins as a separate knob
        def beard_field(x, y, z):
            cheek = -0.2 + 0.19 * np.clip(np.abs(x) / 0.3, 0, 1.2) ** 1.6 + 0.3 * np.clip((0.12 - y) / 0.12, 0, 1) ** 2   # up the cheek and into the sideburn
            mouth = 1 - np.sqrt((x / 0.124) ** 2 + ((z + 0.3) / 0.054) ** 2)                                         # > 0 inside the mouth
            return np.maximum(np.maximum(z - cheek, mouth * 0.06), -(y + 0.04))
        face_patch(hd, rig, ch, ch + '_beardbase', beard_field, 0.014, REG['hair'])
        beard = []
        jaw_t = lambda s_: -60 + 22 * (abs(s_) / 80.0) ** 1.3
        for layer, (dt, nloc, lo, hi, off) in enumerate(((0, 13, 0.28, 0.36, 0.0), (-10, 10, 0.24, 0.3, 0.5))):
            for i in range(nloc):
                s0 = -80 + 160 * (i + off) / (nloc - 1 + 2 * off) + J(3)
                if abs(s0) > 72 and layer:
                    continue
                r0 = S(jaw_t(s0) + dt + J(5), s0, 0.0)                              # rooted inside the body of the beard, never in a neat row
                nr = outward(r0)
                ln = (lo + (hi - lo) * max(0.0, 1 - abs(s0) / 80.0) ** 1.2) * (1 + J(0.22)) * u
                fork = 0.0
                beard.append(([r0, r0 + nr * 0.03 * u + Vector((0, 0, -0.32 * ln)), r0 + nr * 0.04 * u + Vector((fork * 0.5, 0, -0.7 * ln)),
                               r0 + nr * 0.012 * u + Vector((fork - r0.x * 0.22, 0.03 * u, -ln))], (0.085 + J(0.01)) * u))
        for sx in (1, -1):
            for q in range(2):
                y0 = hd['surf'](sx * 0.025, -0.228, 0.01)
                beard.append(([W((sx * 0.012, y0 + 0.012, -0.226 - 0.006 * q)), W((sx * 0.085, y0 + 0.012, -0.236 - 0.008 * q)),
                               W((sx * 0.15, y0 - 0.012, -0.29 - 0.02 * q)), W((sx * (0.2 + 0.02 * q), y0 - 0.04, -0.43 - 0.06 * q))], (0.06 - 0.008 * q) * u))
        strands(ch + '_beard', beard, REG['hair'], rig, 'head', flat=0.6, flat_dir=outward, profile='wisp')
        # two thick plaits hang from the chin, each bound with a gold band above a loose tuft
        tufts = []
        for sx in (1, -1):
            y0 = hd['surf'](sx * 0.1, -0.44) - 0.03
            for k in range(6):
                c = W((sx * (0.17 + 0.012 * k), y0 + 0.01, -0.58 - 0.125 * k))
                tl = (1 if k % 2 else -1) * 0.62
                oriented('%s_plait%d%d' % (ch, sx, k), c, ((0.11 - 0.005 * k) * u, 0.095 * u, 0.105 * u),
                         Vector((1, 0, tl)), Vector((0, 1, 0)), Vector((-tl, 0, 1)), REG['hair'], rig, 'head')
            cb = W((sx * 0.235, y0 + 0.01, -1.33))
            ring('%s_band%d' % (ch, sx), cb, (0, 0, 1), 0.085 * u, 0.045 * u, REG['accent'], rig, 'head', segs=12, flat=1.9)
            for q in (-1, 0, 1):
                tufts.append(([cb, cb + Vector((q * 0.03 * u, 0, -0.12 * u)), cb + Vector((q * 0.07 * u, 0.01 * u, -0.3 * u))], 0.07 * u))
        strands(ch + '_tufts', tufts, REG['hair'], rig, 'head', flat=0.8, flat_dir=lambda c: Vector((0, 1, 0)), profile='chunk')
    if ch == 'coach':
        y0 = hd['surf'](0, -0.42)
        strands(ch + '_goatee', [([W((sx * 0.03, y0 + 0.01, -0.4)), W((sx * 0.025, y0 + 0.03, -0.5)), W((sx * 0.01, y0 + 0.02, -0.62))], 0.045 * u) for sx in (1, -1)],
                REG['hair'], rig, 'head', flat=0.7, flat_dir=outward)


def face_and_hair(B, rig, ch):
    z, D = B.z, B.d
    u = B.u * D.get('head', 1.0)      # everything on the head is measured in head-sized units from the chin
    hz = z['chin'] + 0.45 * u
    # eyes and brows: small dark shapes set into the face
    for sx in (1, -1):
        ellipsoid('eyewhite.%d' % sx, (sx * 0.155 * u, 0.355 * u, hz + 0.01 * u), (0.095 * u, 0.04 * u, 0.06 * u), REG['white'], rig, 'head')
        ellipsoid('eye.%d' % sx, (sx * 0.14 * u, 0.385 * u, hz + 0.0 * u), (0.045 * u, 0.025 * u, 0.055 * u), REG['eye'], rig, 'head')
        # brows slant down toward the nose: a scowl
        ellipsoid('brow.%d' % sx, (sx * 0.16 * u, 0.39 * u, hz + 0.085 * u), (0.13 * u, 0.05 * u, 0.04 * u), REG['hair'], rig, 'head',
                  axis=(-sx * 0.42, 0.15, 1))
    ellipsoid('mouth', (0, 0.36 * u, z['chin'] + 0.16 * u), (0.1 * u, 0.03 * u, 0.02 * u), REG['eye'], rig, 'head')
    for sx in (1, -1):   # the corners of the mouth turn down
        ellipsoid('mouthc.%d' % sx, (sx * 0.1 * u, 0.345 * u, z['chin'] + 0.14 * u), (0.03 * u, 0.025 * u, 0.02 * u), REG['eye'], rig, 'head')
    if ch == 'eum':      # an old cut across the cheek
        ellipsoid('scar', (0.17 * u, 0.4 * u, hz + 0.1 * u), (0.018 * u, 0.02 * u, 0.2 * u), REG['eye'], rig, 'head', axis=(0.35, 0, 1))
    style = D['hair']
    top = z['chin'] + 0.98 * u

    def cap(name, lo, back=0.0, h=0.06, front=0.32):
        # a skull cap of hair, sitting just over the cranium
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, location=(0, -0.04 * u - back * u, hz + 0.08 * u))
        ob = bpy.context.view_layer.objects.active
        ob.name = name
        ob.scale = (0.43 * u, 0.5 * u, 0.48 * u + h * u)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        gone = [v for v in bm.verts if v.co.z < hz + lo * u or (v.co.y > front * u and v.co.z < hz + 0.28 * u)]
        bmesh.ops.delete(bm, geom=gone, context='VERTS')
        bm.to_mesh(ob.data)
        bm.free()
        mat(ob, REG['hair'])
        bind_to_bone(ob, rig, 'head')
        return ob

    if style == 'spiky':
        cap('hair', -0.05)
        for k in range(11):
            ang = (k / 10 - 0.5) * 2.4
            base = Vector((math.sin(ang) * 0.3 * u, -0.05 * u + math.cos(ang) * 0.05 * u - 0.12 * u * abs(ang), top - 0.25 * u))
            tip = base + Vector((math.sin(ang) * 0.25 * u, -0.38 * u - 0.1 * u * (k % 2), 0.28 * u + 0.08 * u * (k % 3)))
            cone('spike%d' % k, base, tip, 0.15 * u, REG['hair'], rig, 'head')
    elif style == 'swept':
        cap('hair', -0.15, back=0.03)
        for k in range(9):
            ang = (k / 8 - 0.5) * 2.0
            base = Vector((math.sin(ang) * 0.32 * u, 0.25 * u - 0.05 * u * abs(ang), top - 0.18 * u))
            tip = base + Vector((math.sin(ang) * 0.2 * u, -0.75 * u, -0.05 * u - 0.12 * u * (k % 3)))
            cone('lock%d' % k, base, tip, 0.17 * u, REG['hair'], rig, 'head')
    elif style == 'crop' and K > 1:   # combed straight back in long sharp strands
        cap('hair', 0.0, h=0.03, front=0.3)
        for k in range(13):
            ang = (k / 12 - 0.5) * 2.6
            base = Vector((math.sin(ang) * 0.34 * u, 0.3 * u - 0.16 * u * abs(ang), top - 0.12 * u - 0.1 * u * abs(ang)))
            cone('strand%d' % k, base, base + Vector((math.sin(ang) * 0.12 * u, -0.85 * u - 0.1 * u * (k % 3), -0.12 * u + 0.1 * u * (k % 2))), 0.13 * u, REG['hair'], rig, 'head')
        ellipsoid('goatee', (0, 0.33 * u, z['chin'] + 0.03 * u), (0.09 * u, 0.06 * u, 0.14 * u), REG['hair'], rig, 'head')
    elif style == 'crest':            # shaved sides, a tall jagged crest front to back, a forked braided beard
        for k in range(12):
            t = k / 11
            base = Vector((0, (0.32 - 0.85 * t) * u, top - 0.08 * u - 0.5 * u * t * t))
            hgt = (0.5 + 0.28 * math.sin(k * 1.9) + 0.25 * (1 - abs(t - 0.4))) * u
            cone('crest%d' % k, base, base + Vector((0.08 * u * math.sin(k * 3.1), (0.12 - 0.5 * t) * u, hgt)), 0.17 * u, REG['hair'], rig, 'head')
        ellipsoid('beardbase', (0, 0.2 * u, z['chin'] + 0.1 * u), (0.3 * u, 0.2 * u, 0.2 * u), REG['hair'], rig, 'head')
        for sx in (1, -1):
            for k in range(4):
                ellipsoid('braid%d.%d' % (k, sx), (sx * (0.13 + 0.02 * k) * u, 0.3 * u, z['chin'] - (0.05 + 0.15 * k) * u), ((0.1 - 0.015 * k) * u,) * 3, REG['hair'], rig, 'head')
            ellipsoid('braidring.%d' % sx, (sx * 0.2 * u, 0.3 * u, z['chin'] - 0.62 * u), (0.06 * u,) * 3, REG['metal'], rig, 'head')
        ellipsoid('moustache', (0, 0.4 * u, z['chin'] + 0.25 * u), (0.17 * u, 0.05 * u, 0.045 * u), REG['hair'], rig, 'head')
    elif style == 'crop':
        cap('hair', 0.05, h=0.03, front=0.28)
        ellipsoid('goatee', (0, 0.31 * u, z['chin'] + 0.05 * u), (0.1 * u, 0.06 * u, 0.12 * u), REG['hair'], rig, 'head')
    elif style == 'short':   # cropped, swept back off the forehead
        cap('hair', 0.02, h=0.05, front=0.3)
        for k in range(7):
            ang = (k / 6 - 0.5) * 1.8
            base = Vector((math.sin(ang) * 0.3 * u, 0.3 * u - 0.08 * u * abs(ang), top - 0.14 * u))
            cone('sweep%d' % k, base, base + Vector((math.sin(ang) * 0.1 * u, -0.42 * u, 0.1 * u)), 0.14 * u, REG['hair'], rig, 'head')
    elif style == 'beard':
        cap('hair', 0.1, h=0.02)
        ellipsoid('topknot', (0, -0.35 * u, top - 0.05 * u), (0.16 * u, 0.16 * u, 0.14 * u), REG['hair'], rig, 'head')
        ellipsoid('beard', (0, 0.22 * u, z['chin'] + 0.12 * u), (0.3 * u, 0.2 * u, 0.24 * u), REG['hair'], rig, 'head')
        ellipsoid('moustache', (0, 0.38 * u, z['chin'] + 0.25 * u), (0.14 * u, 0.05 * u, 0.04 * u), REG['hair'], rig, 'head')


# ------------------------------------------------------------------ the ID shader
_MATS = {}


CAST = True          # high-res pass: light the figure with a real sun so forms cast shadows on each other (jaw on neck, brow on eye, arm on chest)
HALF = (KEY + Vector((0, -1, 0))).normalized()     # half-way between the key light and the camera: where hair catches a highlight


def material(region):
    """The ID shader. Red = which material. Green = which tone: 0 shadow, 1 mid, 2 light, 3 rim / highlight.
    Tone comes from the key light (with cast shadows in the high-res pass); the rim light is drawn from the normal alone."""
    if region in _MATS:
        return _MATS[region]
    m = bpy.data.materials.new('id%d' % region)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    N = nt.nodes.new
    out = N('ShaderNodeOutputMaterial')
    em = N('ShaderNodeEmission')
    geo = N('ShaderNodeNewGeometry')
    comb = N('ShaderNodeCombineXYZ')
    nt.links.new(em.outputs[0], out.inputs[0])

    def dot(vec):
        n = N('ShaderNodeVectorMath')
        n.operation = 'DOT_PRODUCT'
        n.inputs[1].default_value = vec
        nt.links.new(geo.outputs['Normal'], n.inputs[0])
        return n.outputs['Value']

    def math_(op, a, b=None):
        n = N('ShaderNodeMath')
        n.operation = op
        for k, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[k].default_value = v
            else:
                nt.links.new(v, n.inputs[k])
        return n.outputs[0]

    if CAST and K > 1:        # how much key light actually arrives here: N.L, cut to nothing where something stands in the way
        diff = N('ShaderNodeBsdfDiffuse')
        diff.inputs['Color'].default_value = (1, 1, 1, 1)
        s2r = N('ShaderNodeShaderToRGB')
        nt.links.new(diff.outputs[0], s2r.inputs[0])
        bw = N('ShaderNodeRGBToBW')
        nt.links.new(s2r.outputs['Color'], bw.inputs[0])
        lit = bw.outputs[0]
    else:
        lit = dot(KEY)
    tone = math_('ADD', math_('GREATER_THAN', lit, 0.14 if K > 1 else 0.08), math_('GREATER_THAN', lit, 0.62))     # big, hard shadow shapes
    dv = N('ShaderNodeVectorMath')
    dv.operation = 'DOT_PRODUCT'
    nt.links.new(geo.outputs['Normal'], dv.inputs[0])
    nt.links.new(geo.outputs['Incoming'], dv.inputs[1])
    rim = math_('MULTIPLY', math_('GREATER_THAN', dot(RIM), 0.42), math_('LESS_THAN', math_('ABSOLUTE', dv.outputs['Value']), 0.42))
    if region == REG['hair'] and K > 1:      # hair: a bright band where each lock turns to the light
        spec = math_('MULTIPLY', math_('GREATER_THAN', dot(HALF), 0.9), math_('GREATER_THAN', lit, 0.3))
        rim = math_('MAXIMUM', rim, spec)
    mix = N('ShaderNodeMix')
    mix.data_type = 'FLOAT'
    nt.links.new(rim, mix.inputs['Factor'])
    mix.inputs[3].default_value = 3.0
    if region in (REG['glow'], REG['eye'], REG['white'], REG['iris']):       # these keep one flat tone
        mix.inputs[2].default_value = 2.0
        if region in (REG['eye'], REG['white'], REG['iris']):
            mix.inputs[3].default_value = 2.0
    else:
        nt.links.new(tone, mix.inputs[2])
    g = N('ShaderNodeMath')
    g.operation = 'MULTIPLY_ADD'
    g.inputs[1].default_value = 0.2
    g.inputs[2].default_value = 0.2
    nt.links.new(mix.outputs[0], g.inputs[0])
    comb.inputs[0].default_value = region / 16.0
    nt.links.new(g.outputs[0], comb.inputs[1])
    comb.inputs[2].default_value = 0.5
    nt.links.new(comb.outputs[0], em.inputs['Color'])
    em.inputs['Strength'].default_value = 1.0
    _MATS[region] = m
    return m


def mat(ob, region):
    ob.data.materials.clear()
    ob.data.materials.append(material(region))


# ------------------------------------------------------------------ camera, render settings, ink lines
def setup_render(ch):
    w, h, ax, ay = CELLS['chars'][ch]['frame']
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = w * K * SS, h * K * SS
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.dither_intensity = 0.0
    sc.render.filter_size = 0.01
    try:
        sc.eevee.taa_render_samples = 1
    except Exception:
        pass
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = 0
    sc.view_settings.gamma = 1
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '8'
    sc.world = sc.world or bpy.data.worlds.new('w')
    try:                                   # no ambient light at all: shadow means shadow
        sc.world.use_nodes = True
        for n in sc.world.node_tree.nodes:
            if n.type == 'BACKGROUND':
                n.inputs['Color'].default_value = (0, 0, 0, 1)
                n.inputs['Strength'].default_value = 0.0
    except Exception:
        pass
    sc.world.color = (0, 0, 0)
    if CAST and K > 1:                     # the key light as a real sun (strength pi makes a white surface read exactly N.L)
        ld = bpy.data.lights.new('key', 'SUN')
        ld.energy = math.pi
        ld.angle = 0.0
        ld.use_shadow = True
        for k, v in (('shadow_filter_radius', 0.0), ('shadow_maximum_resolution', 0.0005), ('use_shadow_jitter', False)):
            try:
                setattr(ld, k, v)
            except Exception:
                pass
        lo = link(bpy.data.objects.new('key', ld))
        lo.rotation_mode = 'QUATERNION'
        lo.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(KEY)
        try:
            sc.eevee.use_shadows = True
            sc.eevee.shadow_ray_count = 1
            sc.eevee.shadow_step_count = 6
        except Exception:
            pass
    # ink: Freestyle draws the silhouette, inner contours, creases and the borders between materials
    sc.render.use_freestyle = True
    sc.render.line_thickness_mode = 'ABSOLUTE'
    sc.render.line_thickness = 1.0
    vl = sc.view_layers[0]
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    fs.crease_angle = math.radians(128)
    ls = fs.linesets[0] if fs.linesets else fs.linesets.new('ink')
    ls.select_by_visibility = True
    ls.visibility = 'VISIBLE'
    ls.select_silhouette = True
    ls.select_border = True
    ls.select_crease = True
    ls.select_material_boundary = True
    ls.select_contour = True
    ls.linestyle.color = (0, 0, 0)
    ls.linestyle.thickness = 3.0 if K == 1 else SS * 2.3     # a bold brush outline
    ls.linestyle.thickness_position = 'INSIDE'
    ls.linestyle.alpha = 1.0
    if K > 1:
        # high-res pass: a second, finer pen draws the anatomy inside the figure (muscle ridges and valleys,
        # the soft contours where a form turns away, sharp creases), the lines a comic inker adds by hand
        ls.select_crease = False
        fs.kr_derivative_epsilon = 0.0
        fs.sphere_radius = 1.0
        fs.use_smoothness = True
        fs.use_suggestive_contours = False
        fs.use_ridges_and_valleys = False
        fs.crease_angle = math.radians(150)
        while len(fs.linesets) > 1:
            fs.linesets.remove(fs.linesets[-1])
        l2 = fs.linesets.new('anatomy')
        l2.linestyle = bpy.data.linestyles.new('anatomy')
        l2.select_by_visibility = True
        l2.visibility = 'VISIBLE'
        for k in ('silhouette', 'border', 'contour', 'material_boundary', 'edge_mark', 'external_contour'):
            setattr(l2, 'select_' + k, False)
        l2.select_crease = True
        l2.select_suggestive_contour = False   # these wander on sculpted skin; cast shadows and creases carry the anatomy instead
        l2.select_ridge_valley = False     # too scratchy on sculpted forms
        l2.linestyle.use_length_min = True  # drop specks: only strokes long enough to read as a drawn line
        l2.linestyle.length_min = 2.5 * K * SS
        l2.linestyle.chaining = 'PLAIN'
        l2.linestyle.color = (0, 0, 0)
        l2.linestyle.thickness = SS * 1.15
        l2.linestyle.alpha = 1.0
    cam = bpy.data.cameras.new('cam')
    cam.type = 'ORTHO'
    cam.ortho_scale = max(w, h)
    co = link(bpy.data.objects.new('cam', cam))
    co.location = (w / 2 - ax, -400, ay - h / 2)
    co.rotation_euler = (math.radians(90), 0, 0)
    cam.clip_start, cam.clip_end = 1, 1000
    sc.camera = co


# ------------------------------------------------------------------ posing from the game's numbers
class Poser:
    def __init__(self, B, rig, turn):
        self.B, self.rig, self.turn = B, rig, turn
        self.rest = {b.name: b.matrix_local.to_quaternion() for b in rig.data.bones}
        self.dir = {b.name: (b.tail_local - b.head_local).normalized() for b in rig.data.bones}
        self.order = [b.name for b in rig.data.bones]   # parents come first

    def pose(self, f, hands=None):
        ex = f[13] if len(f) > 13 else {}
        lean, head, aF0, aF1, aB0, aB1, lF0, lF1, lB0, lB1, dy, dx, mode = f[:13]
        LA, AA = ex.get('legs', (0.3, 0.2, 0.3, 0.2)), ex.get('arms', (0.34, 0.12, 0.34, 0.12))
        B, rig, R = self.B, self.rig, math.radians
        Xq = lambda a: Quaternion((1, 0, 0), a)
        Zq = lambda a: Quaternion((0, 0, 1), a)
        Dw = {}
        # spine lean, spread down the back; positive lean = forward
        L = -R(lean)
        reach = lambda a0, a1: math.sin(R(a0)) + math.sin(R(a0 + a1))
        tw = max(-0.6, min(0.6, (reach(aB0, aB1) - reach(aF0, aF1)) * 0.3 + (max(0, math.sin(R(lB0))) - max(0, math.sin(R(lF0)))) * 0.35))
        Dw['pelvis'] = Zq(-tw * 0.3) @ Xq(L * 0.1)
        Dw['spine1'] = Zq(-tw * 0.65) @ Xq(L * 0.45)
        Dw['chest'] = Zq(-tw) @ Xq(L * 0.9)
        Dw['neck'] = Zq(-tw * 0.5) @ Xq(L * (0.55 if K > 1 else 0.9) - R(head) * 0.4)
        Dw['head'] = Zq(R(-22)) @ Xq(L * (0.12 if K > 1 else 0.4) - R(head) * 0.8)    # the head turns a little toward the viewer, stays on target
        vec = lambda a, lat: Vector((lat, math.sin(R(a)), -math.cos(R(a)))).normalized()

        def limb(up, lo, a0, a1, sx, lat0, lat1):
            d0, d1 = vec(a0, sx * lat0), vec(a0 + a1, sx * lat1)
            Q0 = self.dir[up].rotation_difference(d0)
            Dw[up] = Q0
            Dw[lo] = (Q0 @ self.dir[lo]).rotation_difference(d1) @ Q0
            return Dw[lo]

        limb('uarm.R', 'farm.R', aF0, aF1, 1, AA[0], AA[1])
        limb('uarm.L', 'farm.L', aB0, aB1, -1, AA[2], AA[3])
        limb('thigh.R', 'shin.R', lF0, lF1, 1, LA[0], LA[1])
        limb('thigh.L', 'shin.L', lB0, lB1, -1, LA[2], LA[3])
        tp = 0.5 if mode == 1 else 0.9 if mode == 2 else 0.0
        for sd in ('R', 'L'):
            Dw['foot.' + sd] = Xq(-tp) @ Quaternion()
            # the fist keeps lining up with the forearm, turned slightly in
            Dw['hand.' + sd] = Dw['farm.' + sd]
        tgt = {}
        if B.hand:
            modes = hands or B.d.get('hands', ('fist', 'fist'))
            for sd, mode in zip(('R', 'L'), modes):
                hf, hp_ = B.hand[sd], HANDS[mode]
                d, s, pn = hf['d'], hf['s'], hf['pn']
                if hp_['wrist']:
                    Dw['hand.' + sd] = Dw['farm.' + sd] @ Quaternion(d.cross(pn).normalized(), -R(hp_['wrist']))
                for i in range(4):
                    for k in range(3):
                        a = R(hp_['curl'][k])
                        tgt['f%d%d.%s' % (i, k, sd)] = ((d * math.cos(a) + pn * math.sin(a)) + s * (1.5 - i) * hp_['splay'] * (1 if k == 0 else 0.6)).normalized()
                for k in range(3):
                    t = hp_['thumb'][k]
                    tgt['th%d.%s' % (k, sd)] = (d * t[0] + s * t[1] + pn * t[2]).normalized()
        # apply: basis = rest^-1 * Dparent^-1 * D * rest
        D = {}
        for n in self.order:
            b = rig.data.bones[n]
            p = b.parent.name if b.parent else None
            Dp = D[p] if p else Quaternion()
            Db = Dw.get(n, Dp)
            if n in tgt:        # finger bones: aim at their target, carried by the hand's own rotation
                Db = D['hand.' + n[-1]] @ self.dir[n].rotation_difference(tgt[n])
            D[n] = Db
            Rr = self.rest[n]
            rig.pose.bones[n].rotation_quaternion = Rr.inverted() @ Dp.inverted() @ Db @ Rr
        # place it: stand on the floor, or hang at the jump height, or lie flat
        self.turn.location = (0, 0, 0)
        bpy.context.view_layer.update()
        M = rig.matrix_world
        P = lambda n, tail=False: M @ (rig.pose.bones[n].tail if tail else rig.pose.bones[n].head)
        low = min(min(P('foot.' + sd).z - B.z['ankle'], P('toe.' + sd, True).z - B.u * 0.08) for sd in ('R', 'L'))
        hip = P('pelvis')
        s = B.s
        if mode == 2:
            hz = 9 * s
        elif mode == 1:
            hz = max(hip.z - low + 2, 46 * s - dy * s)
        else:
            hz = hip.z - low
        self.turn.location = (dx * ZOOM - hip.x, -hip.y, hz - hip.z)
        bpy.context.view_layer.update()
        wa, ne = P('spine1'), P('neck')
        return [round(wa.x - 3.5 * s), round(wa.z + 1), round(ne.x + 2.5 * s), round(ne.z - 2 * s)]


# ------------------------------------------------------------------ build
STATE = {}


def build(ch, parts=('dress', 'hands', 'feet', 'head')):
    """Build a fighter. `parts` can leave pieces out, to work on one extremity at a time."""
    t0 = time.time()
    clear()
    _MATS.clear()
    _TAPER.clear()
    B = Body(ch)
    rig = build_armature(B)
    body = build_body_mesh(B, rig)
    mat(body, REG['skin'])
    skin(body, rig)
    if 'dress' in parts:
        dress(B, body, rig)
    if K > 1:
        if 'hands' in parts:
            hands(B, rig)
        if 'feet' in parts:
            feet(B, rig)
        if 'head' in parts:
            hair2(B, rig, ch, head_mesh(B, rig, ch))
    else:
        face_and_hair(B, rig, ch)
    # one turn-table empty holds the whole fighter: it yaws them toward the camera and places them on the floor
    turn = link(bpy.data.objects.new('turn', None))
    turn.rotation_euler = (0, 0, -(math.pi / 2 + YAW))
    rig.parent = turn
    setup_render(ch)
    STATE.update(ch=ch, B=B, rig=rig, body=body, turn=turn, poser=Poser(B, rig, turn), parts=tuple(parts))
    return dict(ch=ch, u=round(B.u, 2), height=round(B.H, 1), seconds=round(time.time() - t0, 1),
                verts=len(body.data.vertices), objects=len(bpy.data.objects))


def frame_index(row, i):
    k = 0
    for name, n in CELLS['rows']:
        if name == row:
            return k + i
        k += n
    raise KeyError(row)


def render_cell(f, path, hands=None):
    sc = bpy.context.scene
    anc = STATE['poser'].pose(f, hands)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return anc


def shrink(path, w, h):
    """Load a 4x render and shrink it: each pixel takes the most common of its 16 samples; ink wins when it covers a third."""
    img = bpy.data.images.load(path, check_existing=False)
    buf = np.empty(h * SS * w * SS * 4, np.float32)
    img.pixels.foreach_get(buf)
    a = (buf.reshape(h * SS, w * SS, 4) * 255 + 0.5).astype(np.uint32)
    bpy.data.images.remove(img)
    a = a[::-1]
    op = a[..., 3] >= 128
    key = np.where(op, (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2] | (1 << 24), 0)
    blk = key.reshape(h, SS, w, SS).transpose(0, 2, 1, 3).reshape(h, w, SS * SS)
    srt = np.sort(blk, axis=2)
    cnt = (srt[:, :, :, None] == srt[:, :, None, :]).sum(3)
    best = np.take_along_axis(srt, cnt.argmax(2)[..., None], 2)[..., 0]
    clear_n = (blk == 0).sum(2)
    ink = (((blk >> 16) & 255) < 24) & (((blk >> 8) & 255) < 24) & (blk != 0)
    ink_n = ink.sum(2)
    out = np.zeros((h, w, 4), np.uint8)
    solid = clear_n <= SS * SS // 2
    out[..., 0] = (best >> 16) & 255
    out[..., 1] = (best >> 8) & 255
    out[..., 2] = best & 255
    out[..., 3] = np.where(solid & (best != 0), 255, 0)
    inked = solid & (ink_n >= max(2, SS * SS // 3))
    out[inked] = (0, 0, 0, 255)
    return out


def save_png(arr, path):
    h, w = arr.shape[:2]
    img = bpy.data.images.new('tmp', w, h, alpha=True)
    img.pixels[:] = (arr[::-1].astype(np.float32) / 255.0).ravel()
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def preview(ch, cells, name='preview'):
    """Render a handful of cells, e.g. [('idle',0),('sHK',5)], side by side."""
    if STATE.get('ch') != ch:
        build(ch)
    w, h = cell_size(ch)
    tmp = os.path.join(ROOT, 'out', '_cell.png')
    strip = np.zeros((h, w * len(cells), 4), np.uint8)
    t0 = time.time()
    for k, (row, i) in enumerate(cells):
        f = STANCE[ch] if row == 'stance' else CELLS['chars'][ch]['frames'][frame_index(row, i)]
        render_cell(f, tmp)
        strip[:, k * w:(k + 1) * w] = shrink(tmp, w, h)
    save_png(strip, os.path.join(ROOT, 'out', name + '_' + ch + '.png'))
    return dict(seconds=round(time.time() - t0, 1))


# ------------------------------------------------------------------ the whole sheet, a frame per timer tick
JOB = {}


def sheet_job(ch):
    if STATE.get('ch') != ch:
        build(ch)
    w, h = cell_size(ch)
    cols = max(n for _, n in CELLS['rows'])
    JOB.clear()
    JOB.update(ch=ch, w=w, h=h, k=0, frames=CELLS['chars'][ch]['frames'], sheet=np.zeros((h * len(CELLS['rows']), w * cols, 4), np.uint8),
               anchors={}, cells=[(r, i, ri) for ri, (r, n) in enumerate(CELLS['rows']) for i in range(n)], t0=time.time(), done=False, err=None)

    def tick():
        try:
            if JOB['k'] >= len(JOB['cells']):
                save_png(JOB['sheet'], os.path.join(ROOT, 'out', ch + '_id.png'))
                json.dump(JOB['anchors'], open(os.path.join(ROOT, 'out', ch + '_anchors.json'), 'w'))
                JOB['done'] = True
                return None
            r, i, ri = JOB['cells'][JOB['k']]
            tmp = os.path.join(ROOT, 'out', '_cell.png')
            anc = render_cell(JOB['frames'][JOB['k']], tmp)
            JOB['sheet'][ri * h:(ri + 1) * h, i * w:(i + 1) * w] = shrink(tmp, w, h)
            JOB['anchors'].setdefault(r, []).extend(anc)
            JOB['k'] += 1
            return 0.01
        except Exception as e:
            import traceback
            JOB['err'] = traceback.format_exc()
            return None

    bpy.app.timers.register(tick, first_interval=0.1)
    return dict(started=ch, cells=len(JOB['cells']))


def job_status():
    return dict(ch=JOB.get('ch'), k=JOB.get('k'), n=len(JOB.get('cells', [])), done=JOB.get('done'), err=JOB.get('err'),
                seconds=round(time.time() - JOB.get('t0', time.time()), 1))


# ------------------------------------------------------------------ portraits for the HUD and the select screen
def portrait(ch, size=64):
    """Head and shoulders, turned further toward the viewer, rendered as an ID image like the sprites."""
    if STATE.get('ch') != ch:
        build(ch)
    B, turn, sc = STATE['B'], STATE['turn'], bpy.context.scene
    f = CELLS['chars'][ch]['frames'][frame_index('idle', 0)]
    STATE['poser'].pose(f)
    keep = (tuple(turn.rotation_euler), sc.camera.location.copy(), sc.camera.data.ortho_scale, sc.render.resolution_x, sc.render.resolution_y)
    turn.rotation_euler = (0, 0, -(math.pi / 2 + math.radians(62)))
    bpy.context.view_layer.update()
    M = STATE['rig'].matrix_world
    neck = M @ STATE['rig'].pose.bones['head'].head
    sc.camera.location = (neck.x + 0.1 * B.u, -400, neck.z + 0.42 * B.u)
    sc.camera.data.ortho_scale = 2.2 * B.u * (1.15 if ch == 'tank' else 1.0)
    sc.render.resolution_x = sc.render.resolution_y = size * SS
    tmp = os.path.join(ROOT, 'out', '_cell.png')
    sc.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    save_png(shrink(tmp, size, size), os.path.join(ROOT, 'out', ch + '_portrait_id.png'))  # portraits are sized directly, not by K
    turn.rotation_euler = keep[0]
    sc.camera.location, sc.camera.data.ortho_scale = keep[1], keep[2]
    sc.render.resolution_x, sc.render.resolution_y = keep[3], keep[4]
    return dict(portrait=ch)


def sheet_chunk(ch, n=25):
    """Render the next n cells of the sheet in this call (steady and easy to watch); saves the sheet when complete."""
    if STATE.get('ch') != ch:
        build(ch)
    w, h = cell_size(ch)
    if JOB.get('ch') != ch or JOB.get('mode') != 'chunk':
        cols = max(k for _, k in CELLS['rows'])
        JOB.clear()
        JOB.update(ch=ch, mode='chunk', k=0, sheet=np.zeros((h * len(CELLS['rows']), w * cols, 4), np.uint8), anchors={},
                   cells=[(r, i, ri) for ri, (r, k) in enumerate(CELLS['rows']) for i in range(k)], done=False)
    t0 = time.time()
    tmp = os.path.join(ROOT, 'out', '_cell.png')
    frames = CELLS['chars'][ch]['frames']
    end = min(len(JOB['cells']), JOB['k'] + n)
    while JOB['k'] < end:
        r, i, ri = JOB['cells'][JOB['k']]
        anc = render_cell(frames[JOB['k']], tmp)
        JOB['sheet'][ri * h:(ri + 1) * h, i * w:(i + 1) * w] = shrink(tmp, w, h)
        JOB['anchors'].setdefault(r, []).extend(anc)
        JOB['k'] += 1
    if JOB['k'] >= len(JOB['cells']) and not JOB['done']:
        save_png(JOB['sheet'], os.path.join(ROOT, 'out', ch + '_id.png'))
        json.dump(JOB['anchors'], open(os.path.join(ROOT, 'out', ch + '_anchors.json'), 'w'))
        JOB['done'] = True
    return dict(ch=ch, k=JOB['k'], n=len(JOB['cells']), done=JOB['done'], seconds=round(time.time() - t0, 1))


def closeup(ch, bone, name, yaw=40, span=3.0, size=420, f=None, hands=None, off=(0, 0, 0), tilt=0, parts=None):
    """Close-up of one part: frame `span` head-heights around a bone, seen from `yaw` degrees off profile."""
    if STATE.get('ch') != ch or (parts is not None and STATE.get('parts') != tuple(parts)):
        build(ch, parts) if parts is not None else build(ch)
    B, turn, sc, rig = STATE['B'], STATE['turn'], bpy.context.scene, STATE['rig']
    keep = (tuple(turn.rotation_euler), sc.camera.location.copy(), sc.camera.data.ortho_scale, sc.render.resolution_x, sc.render.resolution_y)
    turn.rotation_euler = (math.radians(tilt), 0, -(math.pi / 2 + math.radians(yaw)))
    STATE['poser'].pose(f or [0, 0, 8, 12, 8, 12, 4, -6, -4, -6, 0, 0, 0], hands)
    bpy.context.view_layer.update()
    pb = rig.pose.bones[bone]
    c = rig.matrix_world @ ((pb.head + pb.tail) / 2)
    sc.camera.location = (c.x + off[0] * B.u, -400, c.z + off[2] * B.u)
    sc.camera.data.ortho_scale = span * B.u
    sc.render.resolution_x = sc.render.resolution_y = size * SS
    tmp = os.path.join(ROOT, 'out', '_cell.png')
    sc.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    save_png(shrink(tmp, size, size), os.path.join(ROOT, 'out', name + '.png'))
    turn.rotation_euler = keep[0]
    sc.camera.location, sc.camera.data.ortho_scale = keep[1], keep[2]
    sc.render.resolution_x, sc.render.resolution_y = keep[3], keep[4]
    return name

# style: bold-ink-v3
