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
    'tank':  [36, 18, 66, 26, -16, 100, 56, -68, -36, -44, 0, 0, 0],   # wrestler's crouch: one hand reaching to grab, the other cocked at the hip
    'eum':   [22, 6, 80, 12, -10, 130, 60, -72, -46, -8, 0, 0, 0],     # long lunge: spear hand out, rear fist at the ribs, back leg straight
}
YAW = math.radians(40)                   # how far the fighter turns from profile toward the camera
KEY = Vector((-0.85, -0.35, 0.85)).normalized()   # warm key light: upper left, in front
RIM = Vector((0.85, 0.9, 0.45)).normalized()     # rim light: behind, right

# material ids (red channel); colour.py maps them to each colourway
REG = dict(skin=1, top=2, pants=3, accent=4, dark=5, hair=6, eye=7, metal=8, glow=9, top2=10, sole=11, white=12, iris=13)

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
                  hair='mane', head=1.3, traps=1.0, hands=('open', 'fist'), outfit=['singlet', 'cuffs', 'boots2', 'liftbelt', 'chain']),
}
HAIRCOL = {'ace': '#1d1410', 'jab': '#e0a040', 'coach': '#2b2228', 'tank': '#5a3a22', 'eum': '#3a2a1c'}
if 'eum' not in CELLS['chars']:   # until the game has his move data, Eumenes borrows Boss's frames at his own size
    CELLS['chars']['eum'] = dict(body=dict(CELLS['chars']['ace']['body'], h=1.08), frame=[144, 144, 72, 136], frames=CELLS['chars']['ace']['frames'])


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
        top = self.H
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
    nk = 1.08 if K > 1 else 1.0    # a fighter's neck: thick, but narrower than the jaw so the jawline shows
    blob(V(0, -0.02 * u, (z['neck'] + chin) / 2 + 0.05 * u), U(0.27 * D['neck'] * nk, 0.28 * D['neck'] * nk, 0.42))
    for sx in (1, -1):
        blob(V(sx * 0.36 * u * D['neck'], -0.1 * u, z['shoulder'] + (0.1 + 0.28 * tr) * u), U(0.3 + 0.3 * tr, 0.26 + 0.14 * tr, 0.2 + 0.34 * tr))
        if tr > 0.6:
            blob(V(sx * 0.2 * u * D['neck'], -0.12 * u, chin + 0.1 * uh), U(0.3 * tr, 0.3 * tr, 0.4 * tr))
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
        blob(V(0, -0.1 * uh, chin + 0.34 * uh), UH(0.22, 0.24, 0.24))
        for sx in (1, -1):
            a0, a1 = V(sx * 0.27 * uh, -0.08 * uh, chin + 0.28 * uh), V(sx * 0.1 * u, 0.2 * u, z['neck'] - 0.05 * u)
            blob((a0 + a1) / 2, [0.085 * u * D['neck'], 0.085 * u * D['neck'], (a1 - a0).length / 2], a1 - a0, stiff=2.5)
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
        blob(an + V(0, -0.08 * u, -0.17 * u), U(0.15, 0.19, 0.17))                              # heel
        blob(an + V(0, 0.36 * u, -0.2 * u), U(0.18, 0.44, 0.14))                                # foot
        blob(an + V(0, 0.8 * u, -0.26 * u), U(0.17, 0.16, 0.09), stiff=3)                       # toes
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
            cut(EB['foot.' + sd].head_local + V(-sx * 0.12 * u, 0.3 * u, -0.37 * u), U(0.13, 0.2, 0.075))      # the arch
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
    sm.factor, sm.iterations = (0.5, 3) if K > 1 else (0.6, 4)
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


def ring(name, center, axis, radius, thick, region, rig, bone, segs=24, flat=1.0):
    bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=thick, major_segments=segs, minor_segments=8,
                                     location=center)
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    ob.scale = (1, 1, flat)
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


def hands_and_feet(B, rig):
    """One anatomical hand per side, built straight on its finger bones (the pose curls it into a fist, a grab, a spear
    hand or a palm strike); bare feet with five toes, or soled and toe-capped boots."""
    u, D, O, z = B.u, B.d, B.d['outfit'], B.z
    EB = {b.name: b for b in rig.data.bones}
    wrapped = any(k in O for k in ('tapehands', 'knucklewraps', 'wraps'))
    for sd, sx in (('R', 1), ('L', -1)):
        hf = B.hand[sd]
        d, s, pn, PL, wr = hf['d'], hf['s'], hf['pn'], hf['PL'], hf['wr']
        hand = 'hand.' + sd
        preg = REG['accent'] if wrapped else REG['skin']
        # palm: wider than it is thick, slightly cupped; heel of the hand, the thumb's muscle pad and the edge under the little finger
        oriented('H_palm.' + sd, wr + d * 0.52 * PL + pn * 0.02 * PL, (0.44 * PL, 0.17 * PL, 0.56 * PL), s, pn, d, preg, rig, hand)
        oriented('H_heel.' + sd, wr + d * 0.12 * PL, (0.33 * PL, 0.18 * PL, 0.22 * PL), s, pn, d, preg, rig, hand)
        oriented('H_thenar.' + sd, wr + d * 0.36 * PL + s * 0.26 * PL + pn * 0.11 * PL, (0.2 * PL, 0.15 * PL, 0.34 * PL), s, pn, d + s * 0.35, preg, rig, hand)
        oriented('H_hypo.' + sd, wr + d * 0.42 * PL - s * 0.3 * PL + pn * 0.08 * PL, (0.13 * PL, 0.13 * PL, 0.36 * PL), s, pn, d, preg, rig, hand)
        for nm in ('ulna', 'radius'):          # the wrist bones
            sg = 1 if nm == 'radius' else -1
            oriented('H_%s.%s' % (nm, sd), wr - d * 0.04 * PL + s * sg * 0.3 * PL - pn * 0.08 * PL, (0.09 * PL,) * 3, s, pn, d, REG['skin'], rig, 'farm.' + sd)
        for i in range(4):
            w = (1.0, 1.0, 0.95, 0.84)[i]
            kb = EB['f%d0.%s' % (i, sd)]
            oriented('H_knuckle%d.%s' % (i, sd), kb.head_local - pn * 0.05 * PL, (0.115 * PL * w, 0.1 * PL * w, 0.115 * PL * w), s, pn, d, REG['skin'], rig, hand)
            for k in range(3):
                b = EB['f%d%d.%s' % (i, k, sd)]
                ln = (b.tail_local - b.head_local).length
                r = FINGER_R[k] * PL * w
                oriented('H_f%d%d.%s' % (i, k, sd), (b.head_local + b.tail_local) / 2, (r, r * 0.92, ln * 0.72), s, pn, d, REG['skin'], rig, b.name)
                oriented('H_j%d%d.%s' % (i, k, sd), b.head_local.copy(), (r * 1.0, r * 0.95, r * 1.0), s, pn, d, REG['skin'], rig, b.name)   # the joint
            oriented('H_nail%d.%s' % (i, sd), b.tail_local - d * 0.06 * PL - pn * FINGER_R[2] * PL * w * 0.75, (FINGER_R[2] * PL * w * 0.7, 0.012 * PL, 0.075 * PL), s, pn, d, REG['white'], rig, b.name)
        for k in range(3):
            b = EB['th%d.%s' % (k, sd)]
            td = (b.tail_local - b.head_local)
            ln = td.length
            r = (0.15, 0.115, 0.1)[k] * PL
            side = td.cross(pn).normalized()
            oriented('H_th%d.%s' % (k, sd), (b.head_local + b.tail_local) / 2, (r, r * 0.9, ln * 0.62), side, pn, td, REG['skin'], rig, b.name)
        if 'knucklewraps' in O:                # a brass band strapped across the knuckles
            oriented('H_kband.' + sd, wr + d * 0.86 * PL - pn * 0.12 * PL, (0.46 * PL, 0.05 * PL, 0.1 * PL), s, pn, d, REG['metal'], rig, hand)
        mode = 'fist'
        g = 1.0
        # feet
        fb, tb = EB['foot.' + sd], EB['toe.' + sd]
        an = fb.head_local
        s_ = s
        boots = any(k in O for k in ('boots', 'boots2', 'shoes'))
        if boots:
            reg = REG['sole']
            slab('sole.' + sd, an + V(0, 0.3 * u, -0.345 * u), (0.2 * u, 0.5 * u, 0.035 * u), reg, rig, 'foot.' + sd)       # flat sole
            slab('solefront.' + sd, an + V(0, 0.88 * u, -0.345 * u), (0.19 * u, 0.14 * u, 0.035 * u), reg, rig, 'toe.' + sd)
            slab('heel.' + sd, an + V(0, -0.1 * u, -0.3 * u), (0.19 * u, 0.15 * u, 0.08 * u), reg, rig, 'foot.' + sd)
            for q in range(2):                 # creases where the boot folds at the ankle
                ring('crease%d.%s' % (q, sd), an + V(0, 0.05 * u, (0.02 + 0.1 * q) * u), (0, 0.35, 1), 0.2 * u * D['thigh'] ** 0.5, 0.025 * u, REG['sole'], rig, 'shin.' + sd, segs=14)
            if 'shoes' not in O:
                ellipsoid('toecap.' + sd, an + V(0, 0.84 * u, -0.24 * u), (0.2 * u, 0.2 * u, 0.13 * u), REG['metal'] if 'boots2' in O else REG['dark'], rig, 'toe.' + sd)
        else:
            for i in range(5):     # big toe on the inside
                w = (0.07, 0.055, 0.05, 0.047, 0.042)[i]
                x = -sx * (0.13 - i * 0.068) * u
                ellipsoid('toe%d.%s' % (i, sd), an + V(x, (0.98 - 0.035 * i) * u, -0.29 * u), (w * u, 0.11 * u, w * 0.85 * u), REG['skin'], rig, 'toe.' + sd)
                ellipsoid('toej%d.%s' % (i, sd), an + V(x, (0.84 - 0.03 * i) * u, -0.25 * u), (w * 0.9 * u, 0.07 * u, w * 0.9 * u), REG['skin'], rig, 'toe.' + sd)
                ellipsoid('toenail%d.%s' % (i, sd), an + V(x, (1.02 - 0.035 * i) * u, -0.29 * u + w * 0.75 * u), (w * 0.6 * u, 0.045 * u, 0.012 * u), REG['white'], rig, 'toe.' + sd)
            ellipsoid('ball.' + sd, an + V(-sx * 0.06 * u, 0.7 * u, -0.27 * u), (0.2 * u, 0.14 * u, 0.09 * u), REG['skin'], rig, 'foot.' + sd)
            ellipsoid('anklebone.' + sd, an + V(sx * 0.14 * u, -0.02 * u, 0.02 * u), (0.05 * u, 0.065 * u, 0.065 * u), REG['skin'], rig, 'shin.' + sd)
            ellipsoid('ankleboneIn.' + sd, an + V(-sx * 0.13 * u, 0.0, 0.06 * u), (0.045 * u, 0.06 * u, 0.06 * u), REG['skin'], rig, 'shin.' + sd)
            ellipsoid('achilles.' + sd, an + V(0, -0.17 * u, 0.12 * u), (0.05 * u, 0.05 * u, 0.2 * u), REG['skin'], rig, 'shin.' + sd)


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
            ellipsoid('sandalsole.' + sd, EB['foot.' + sd].head_local + V(0, 0.4 * u, -0.34 * u), (0.21 * u, 0.68 * u, 0.05 * u), REG['dark'], rig, 'foot.' + sd)
            ring('sstrap2.' + sd, EB['foot.' + sd].head_local + V(0, 0.5 * u, -0.22 * u), (0, 1, 0.2), 0.2 * u, 0.035 * u, REG['dark'], rig, 'foot.' + sd)
            ring('sstrap.' + sd, EB['foot.' + sd].head_local + V(0, 0.02 * u, 0.05 * u), (0, 0.3, 1), 0.2 * u, 0.04 * u, REG['dark'], rig, 'shin.' + sd)
        if 'shoes' in O:
            out.append(shell(body, 'shoe.' + sd, lambda i, co, b, sd=sd: b in ('foot.' + sd, 'toe.' + sd) or b == 'shin.' + sd and co.z < z['ankle'] + 0.1 * u, 0.18, REG['accent']))
        if 'boots' in O or 'boots2' in O:
            out.append(shell(body, 'boot.' + sd, lambda i, co, b, sd=sd: b in ('foot.' + sd, 'toe.' + sd) or b == 'shin.' + sd and t_on('shin.' + sd, co) > (0.45 if 'boots2' in O else 0.7),
                             0.32, REG['dark'] if 'boots2' not in O else REG['pants'], folds=0.2, fold_axis='X'))
            if 'boots2' in O:   # laces up the front
                sb = EB['shin.' + sd]
                for k in range(4):
                    tt = 0.55 + k * 0.12
                    p = sb.head_local.lerp(sb.tail_local, tt) + Vector((0, 0.27 * u * D['thigh'], 0))
                    ellipsoid('lace.' + sd + str(k), p, (0.16 * u, 0.04 * u, 0.035 * u), REG['accent'], rig, 'shin.' + sd)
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


# per-fighter head shape: taper (how much the face narrows to the chin), jaw (square jaw corners), cheek (cheekbones),
# long (face length), slant (brow anger), lid (how far the upper lid closes: narrowed eyes), iris colour id
HEADS = {
    'tank':  dict(taper=0.24, jaw=0.05, cheek=0.012, long=0.98, slant=0.55, lid=0.5, nose=1.15, snarl=1, hairline=0.12),
    'eum':   dict(taper=0.4, jaw=0.022, cheek=0.03, long=1.02, slant=0.32, lid=0.5, nose=1.0),
    'coach': dict(taper=0.46, jaw=0.012, cheek=0.034, long=1.08, slant=0.12, lid=0.3, nose=1.1),
    'ace':   dict(taper=0.36, jaw=0.03, cheek=0.022, long=1.0, slant=0.4, lid=0.4, nose=1.0),
    'jab':   dict(taper=0.42, jaw=0.016, cheek=0.026, long=1.0, slant=0.25, lid=0.3, nose=0.95),
}


def head_shape(P, hp):
    """Sculpt a head from a sphere. P: (n,3) points on the unit sphere. Returns head-local coordinates in head heights
    (x side, y front, z up, origin at the centre of the head). Every feature is a smooth push or pull on the surface."""
    x, y, z = P[:, 0] * 0.37, P[:, 1] * 0.46, P[:, 2] * 0.5 * hp['long']
    zn = np.clip(-P[:, 2], 0, 1)
    x = x * (1 - hp['taper'] * zn ** 1.6)                       # the face narrows toward the chin
    y = np.where(y < 0, y * (1 - 0.34 * zn), y * 0.9 * (1 - 0.1 * zn ** 2))   # the skull tucks in above the neck; the face is a flatter plane
    front = np.clip((y - 0.12) / 0.12, 0, 1)
    front = front * front * (3 - 2 * front)
    g = lambda cx, cz, sx, sz: np.exp(-((x - cx) / sx) ** 2 - ((z - cz) / sz) ** 2)
    d = np.zeros_like(y)
    d += 0.02 * np.exp(-((z - 0.125) / 0.035) ** 2) * np.clip(1 - (np.abs(x) / 0.3) ** 4, 0, 1)          # brow ridge
    for sx in (1, -1):
        d -= 0.042 * g(sx * 0.15, 0.045, 0.085, 0.05)                                                   # eye sockets
        d += hp['cheek'] * g(sx * 0.23, -0.06, 0.07, 0.05)                                              # cheekbones
        d -= 0.016 * g(sx * 0.2, -0.2, 0.06, 0.08)                                                      # hollow under them
        d += 0.03 * hp['nose'] * g(sx * 0.055, -0.135, 0.03, 0.025)                                     # nostril wings
    t = np.clip((0.07 - z) / 0.2, 0, 1)
    ends = np.where(z < -0.13, np.exp(-((z + 0.13) / 0.022) ** 2), np.where(z > 0.07, np.exp(-((z - 0.07) / 0.05) ** 2), 1.0))
    d += hp['nose'] * (0.018 + 0.105 * t) * np.exp(-(x / (0.032 + 0.03 * t)) ** 2) * ends               # nose: narrow bridge to a fuller tip
    d += 0.028 * g(0, -0.245, 0.095, 0.022)                                                             # upper lip
    if hp.get('snarl'):                        # lips drawn back off the teeth: the lower lip drops and the corners pull wide
        d += 0.03 * g(0, -0.345, 0.09, 0.022)
        d -= 0.03 * g(0, -0.29, 0.12, 0.028)
    else:
        d += 0.03 * g(0, -0.31, 0.08, 0.026)                                                            # lower lip
        d -= 0.02 * g(0, -0.277, 0.11, 0.011)                                                           # the line between them
    d -= 0.012 * g(0, -0.35, 0.09, 0.02)                                                                # dip above the chin
    d += 0.045 * g(0, -0.44, 0.1, 0.06)                                                                 # chin
    y = y + d * front
    side = np.clip(1 - np.abs(y) / 0.25, 0, 1)
    x = x + np.sign(x) * hp['jaw'] * np.exp(-((z + 0.3) / 0.09) ** 2) * side * (np.abs(x) > 0.12)       # square corners of the jaw
    return np.stack([x, y - 0.03, z], 1)


def head_mesh(B, rig, ch):
    """The sculpted head, eyes with whites, irises and lids, eyebrows, ears and hair."""
    z, D = B.z, B.d
    hp = HEADS.get(ch, HEADS['ace'])
    u = B.u * D.get('head', 1.0)
    chin = z['chin']
    cz = chin + 0.5 * u * hp['long']
    W = lambda p: Vector((p[0] * u, p[1] * u, cz + p[2] * u))            # head-local -> model space
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=96, location=(0, 0, 0))
    ob = bpy.context.view_layer.objects.active
    ob.name = ch + '_head'
    n = len(ob.data.vertices)
    P = np.empty(n * 3, np.float32)
    ob.data.vertices.foreach_get('co', P)
    P = P.reshape(n, 3)
    H = head_shape(P, hp)
    Wd = np.stack([H[:, 0] * u, H[:, 1] * u, cz + H[:, 2] * u], 1).astype(np.float32)
    ob.data.vertices.foreach_set('co', Wd.ravel())
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.update()
    mat(ob, REG['skin'])
    bind_to_bone(ob, rig, 'head')

    def surf(xh, zh):                                                   # how far forward the face is at (x, z)
        m = (np.abs(H[:, 0] - xh) < 0.03) & (np.abs(H[:, 2] - zh) < 0.025) & (H[:, 1] > 0)
        return float(H[m, 1].max()) if m.any() else 0.4

    E = lambda nm, p, h, reg, ax=None: ellipsoid(nm, W(p), [k * u for k in h], reg, rig, 'head', axis=ax)
    for sx in (1, -1):
        ey = surf(sx * 0.15, 0.045)
        E('white.%d' % sx, (sx * 0.15, ey - 0.012, 0.045), (0.062, 0.03, 0.03), REG['white'])
        E('iris.%d' % sx, (sx * 0.142, ey + 0.004, 0.043), (0.027, 0.02, 0.029), REG['iris'])
        E('pupil.%d' % sx, (sx * 0.14, ey + 0.016, 0.043), (0.012, 0.012, 0.014), REG['eye'])
        # upper lid: a dark lash line that comes down over the eye; lower = narrower, harder stare
        E('lid.%d' % sx, (sx * 0.152, ey + 0.004, 0.045 + 0.034 - 0.02 * hp['lid']), (0.072, 0.03, 0.014), REG['eye'], (-sx * 0.25 * hp['slant'], 0, 1))
        E('lidlow.%d' % sx, (sx * 0.152, ey - 0.002, 0.016), (0.055, 0.025, 0.006), REG['eye'])
        by = surf(sx * 0.16, 0.125)
        E('brow.%d' % sx, (sx * 0.16, by + 0.004, 0.118 - 0.012 * hp['slant']), (0.105, 0.028, 0.02), REG['hair'], (-sx * hp['slant'], 0.1, 1))
        E('ear.%d' % sx, (sx * 0.365, -0.05, 0.0), (0.03, 0.075, 0.1), REG['skin'], (sx * 0.25, -0.2, 1))
        E('earin.%d' % sx, (sx * 0.385, -0.04, 0.0), (0.012, 0.04, 0.06), REG['eye'], (sx * 0.25, -0.2, 1))
    if hp.get('snarl'):                        # clenched teeth: two rows, the gaps between them, dark corners
        my = surf(0, -0.29)
        E('mouthdark', (0, my - 0.004, -0.29), (0.115, 0.03, 0.036), REG['eye'])
        E('teethU', (0, my + 0.008, -0.278), (0.095, 0.026, 0.015), REG['white'])
        E('teethL', (0, my + 0.006, -0.304), (0.085, 0.026, 0.013), REG['white'])
        for q in range(-3, 4):
            E('gap%d' % q, (q * 0.026, my + 0.03, -0.29), (0.004, 0.006, 0.026), REG['eye'])
    else:
        my = surf(0, -0.277)
        E('mouthline', (0, my + 0.008, -0.277), (0.085, 0.016, 0.007), REG['eye'])
    return dict(u=u, cz=cz, W=W, E=E, surf=surf, hp=hp, H=H)


def hair2(B, rig, ch, hd):
    """Hair as separate sharp locks over a scalp layer."""
    u, W, hp = hd['u'], hd['W'], hd['hp']
    style = B.d['hair']
    # scalp: the head's own surface above the hairline, lifted slightly
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=48, location=(0, 0, 0))
    ob = bpy.context.view_layer.objects.active
    ob.name = ch + '_scalp'
    n = len(ob.data.vertices)
    P = np.empty(n * 3, np.float32)
    ob.data.vertices.foreach_get('co', P)
    P = P.reshape(n, 3)
    Hh = head_shape(P, hp) * 1.035
    hairline = hp.get('hairline', 0.2)
    keep = (Hh[:, 2] > hairline + 0.5 * np.clip(Hh[:, 1], 0, 1) - 0.17) | ((Hh[:, 1] < -0.02) & (Hh[:, 2] > -0.14))
    Wd = np.stack([Hh[:, 0] * u, Hh[:, 1] * u, hd['cz'] + Hh[:, 2] * u], 1).astype(np.float32)
    ob.data.vertices.foreach_set('co', Wd.ravel())
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep[v.index]], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    for p in ob.data.polygons:
        p.use_smooth = True
    mat(ob, REG['hair'])
    bind_to_bone(ob, rig, 'head')
    rnd = np.random.RandomState(abs(hash(ch)) % 1000)

    def lock(k, base, tip, r, reg=REG['hair']):
        cone('lock%d' % k, W(base), W(tip), r * u, reg, rig, 'head')

    k = 0
    if style in ('crest', 'mane'):       # Stumper: a heavy mane dragged straight back in thick jagged locks to the shoulder blades
        for row in range(5):
            for i in range(9):
                a = (i / 8 - 0.5) * 2.5
                bx, bz = math.sin(a) * (0.3 - 0.02 * row), 0.4 - 0.1 * row - 0.1 * abs(a)
                by = 0.3 - 0.17 * row - 0.2 * abs(a)
                ln = 0.55 + 0.22 * row + 0.2 * rnd.rand()
                lock(k, (bx, by, bz), (bx * 1.35 + 0.08 * rnd.randn(), by - 0.5 - 0.12 * row, bz + 0.12 - ln * (0.25 + 0.2 * row) + 0.1 * rnd.rand()), 0.11 + 0.02 * rnd.rand())
                k += 1
    elif style == 'short':               # Eumenes: short, tousled, pushed back off the brow
        for row in range(4):
            for i in range(9):
                a = (i / 8 - 0.5) * 2.4
                bx, bz, by = math.sin(a) * 0.31, 0.44 - 0.07 * row - 0.1 * abs(a), 0.24 - 0.17 * row - 0.16 * abs(a)
                lock(k, (bx, by, bz), (bx * 1.12 + 0.05 * rnd.randn(), by - 0.34 + 0.06 * rnd.randn(), bz + 0.02 + 0.05 * rnd.rand() - 0.06 * row), 0.1)
                k += 1
        lock(k, (0.1, 0.33, 0.36), (0.2, 0.44, 0.24), 0.06)   # one lock falls over the brow
    else:                                # Tutor and the rest: long strands combed straight back, one streak of white
        for row in range(3):
            for i in range(11):
                a = (i / 10 - 0.5) * 2.6
                bx, bz, by = math.sin(a) * 0.32, 0.43 - 0.08 * row - 0.1 * abs(a), 0.26 - 0.2 * row - 0.18 * abs(a)
                lock(k, (bx, by, bz), (bx * 1.1, by - 0.6 - 0.1 * (i % 3), bz - 0.05 - 0.14 * row), 0.085, REG['white'] if (ch == 'coach' and i in (6, 7) and row < 2) else REG['hair'])
                k += 1
    E = hd['E']
    if ch == 'tank':                     # forked braided beard with iron rings, and a heavy moustache
        E('beardbase', (0, 0.3, -0.42), (0.2, 0.12, 0.12), REG['hair'])
        for sx in (1, -1):
            for q in range(4):
                E('braid%d.%d' % (q, sx), (sx * (0.1 + 0.015 * q), 0.34, -0.52 - 0.13 * q), (0.075 - 0.01 * q,) * 3, REG['hair'])
            E('braidring.%d' % sx, (sx * 0.15, 0.34, -1.03), (0.045,) * 3, REG['metal'])
            E('tache.%d' % sx, (sx * 0.07, hd['surf'](sx * 0.07, -0.21) + 0.01, -0.215), (0.075, 0.03, 0.028), REG['hair'], (sx * 0.5, 0, 1))
    if ch == 'coach':
        E('goatee', (0, hd['surf'](0, -0.42) + 0.0, -0.45), (0.06, 0.035, 0.09), REG['hair'])
    if ch == 'eum':                      # an old cut down the cheek
        E('scar', (0.2, hd['surf'](0.2, -0.1) + 0.004, -0.1), (0.012, 0.012, 0.12), REG['eye'], (0.4, 0, 1))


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


def material(region):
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
    # tone: 0 shadow, 1 mid, 2 light, 3 rim
    dk = N('ShaderNodeVectorMath'); dk.operation = 'DOT_PRODUCT'; dk.inputs[1].default_value = KEY
    dr = N('ShaderNodeVectorMath'); dr.operation = 'DOT_PRODUCT'; dr.inputs[1].default_value = RIM
    dv = N('ShaderNodeVectorMath'); dv.operation = 'DOT_PRODUCT'
    nt.links.new(geo.outputs['Normal'], dk.inputs[0])
    nt.links.new(geo.outputs['Normal'], dr.inputs[0])
    nt.links.new(geo.outputs['Normal'], dv.inputs[0])
    nt.links.new(geo.outputs['Incoming'], dv.inputs[1])
    g1 = N('ShaderNodeMath'); g1.operation = 'GREATER_THAN'; g1.inputs[1].default_value = 0.08
    g2 = N('ShaderNodeMath'); g2.operation = 'GREATER_THAN'; g2.inputs[1].default_value = 0.6
    nt.links.new(dk.outputs['Value'], g1.inputs[0])
    nt.links.new(dk.outputs['Value'], g2.inputs[0])
    tone = N('ShaderNodeMath'); tone.operation = 'ADD'
    nt.links.new(g1.outputs[0], tone.inputs[0])
    nt.links.new(g2.outputs[0], tone.inputs[1])
    r1 = N('ShaderNodeMath'); r1.operation = 'GREATER_THAN'; r1.inputs[1].default_value = 0.42
    nt.links.new(dr.outputs['Value'], r1.inputs[0])
    r2 = N('ShaderNodeMath'); r2.operation = 'LESS_THAN'; r2.inputs[1].default_value = 0.42
    ab = N('ShaderNodeMath'); ab.operation = 'ABSOLUTE'
    nt.links.new(dv.outputs['Value'], ab.inputs[0])
    nt.links.new(ab.outputs[0], r2.inputs[0])
    rim = N('ShaderNodeMath'); rim.operation = 'MULTIPLY'
    nt.links.new(r1.outputs[0], rim.inputs[0])
    nt.links.new(r2.outputs[0], rim.inputs[1])
    # final tone = rim ? 3 : tone
    mix = N('ShaderNodeMix'); mix.data_type = 'FLOAT'
    nt.links.new(rim.outputs[0], mix.inputs['Factor'])
    nt.links.new(tone.outputs[0], mix.inputs[2])
    mix.inputs[3].default_value = 3.0
    if region in (REG['glow'], REG['eye'], REG['white'], REG['iris']):
        mix.inputs[2].default_value = 2.0
        for l in list(nt.links):
            if l.to_node == mix and l.to_socket == mix.inputs[2]:
                nt.links.remove(l)
        if region in (REG['eye'], REG['white'], REG['iris']):
            mix.inputs[3].default_value = 2.0
    g = N('ShaderNodeMath'); g.operation = 'MULTIPLY_ADD'; g.inputs[1].default_value = 0.2; g.inputs[2].default_value = 0.2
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
    sc.world.use_nodes = False
    sc.world.color = (0, 0, 0)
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
    ls.linestyle.thickness = 3.0 if K == 1 else SS * 1.35
    ls.linestyle.thickness_position = 'INSIDE'
    ls.linestyle.alpha = 1.0
    if K > 1:
        # high-res pass: a second, finer pen draws the anatomy inside the figure (muscle ridges and valleys,
        # the soft contours where a form turns away, sharp creases), the lines a comic inker adds by hand
        ls.select_crease = False
        fs.kr_derivative_epsilon = 0.0
        fs.sphere_radius = 1.0
        fs.use_smoothness = True
        fs.use_suggestive_contours = True
        fs.use_ridges_and_valleys = False
        fs.crease_angle = math.radians(140)
        while len(fs.linesets) > 1:
            fs.linesets.remove(fs.linesets[-1])
        l2 = fs.linesets.new('anatomy')
        l2.linestyle = bpy.data.linestyles.new('anatomy')
        l2.select_by_visibility = True
        l2.visibility = 'VISIBLE'
        for k in ('silhouette', 'border', 'contour', 'material_boundary', 'edge_mark', 'external_contour'):
            setattr(l2, 'select_' + k, False)
        l2.select_crease = True
        l2.select_suggestive_contour = True
        l2.select_ridge_valley = False     # too scratchy on sculpted forms
        l2.linestyle.use_length_min = True  # drop specks: only strokes long enough to read as a drawn line
        l2.linestyle.length_min = 2.5 * K * SS
        l2.linestyle.chaining = 'PLAIN'
        l2.linestyle.color = (0, 0, 0)
        l2.linestyle.thickness = SS * 0.9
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
        lean, head, aF0, aF1, aB0, aB1, lF0, lF1, lB0, lB1, dy, dx, mode = f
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

        limb('uarm.R', 'farm.R', aF0, aF1, 1, 0.34, 0.12)
        limb('uarm.L', 'farm.L', aB0, aB1, -1, 0.34, 0.12)
        limb('thigh.R', 'shin.R', lF0, lF1, 1, 0.3, 0.2)
        limb('thigh.L', 'shin.L', lB0, lB1, -1, 0.3, 0.2)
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


def build(ch):
    t0 = time.time()
    clear()
    _MATS.clear()
    B = Body(ch)
    rig = build_armature(B)
    body = build_body_mesh(B, rig)
    mat(body, REG['skin'])
    skin(body, rig)
    dress(B, body, rig)
    if K > 1:
        hands_and_feet(B, rig)
        hair2(B, rig, ch, head_mesh(B, rig, ch))
    else:
        face_and_hair(B, rig, ch)
    # one turn-table empty holds the whole fighter: it yaws them toward the camera and places them on the floor
    turn = link(bpy.data.objects.new('turn', None))
    turn.rotation_euler = (0, 0, -(math.pi / 2 + YAW))
    rig.parent = turn
    setup_render(ch)
    STATE.update(ch=ch, B=B, rig=rig, body=body, turn=turn, poser=Poser(B, rig, turn))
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


def closeup(ch, bone, name, yaw=40, span=3.0, size=420, f=None, hands=None, off=(0, 0, 0), tilt=0):
    """Close-up of one part: frame `span` head-heights around a bone, seen from `yaw` degrees off profile."""
    if STATE.get('ch') != ch:
        build(ch)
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
