"""Stumper's animations for the cut-out engine: skeletons for his six painted poses, and every move as a list of frames.
python3 gen_spec.py <folder with k_<pose>.png and meta.json> <out anim_spec.json>
Image coordinates (x, y down) are turned into anchor coordinates (x right, z up). Turns are in degrees, + = clockwise on screen
(forward and down for a fighter facing right)."""
import json, math, sys, copy

SRC, OUT = sys.argv[1], sys.argv[2]
META = json.load(open(SRC + '/meta.json'))
#            head            tail          reach
RIG_PX = {
    'idle': dict(pelvis=((258, 300), (255, 262), 1), chest=((255, 262), (245, 185), 1.3), head=((300, 175), (318, 130), 0.8),
                 hair1=((250, 100), (165, 105), 1.2), hair2=((165, 105), (95, 150), 0.6),
                 uarmR=((340, 195), (388, 228), 0.9), farmR=((388, 228), (455, 195), 1.1), uarmL=((155, 165), (85, 225), 1.0), farmL=((85, 225), (120, 285), 0.8),
                 thighL=((215, 292), (135, 330), 1), shinL=((135, 330), (105, 420), 1.2), thighR=((305, 292), (385, 322), 1), shinR=((385, 322), (425, 415), 1.2),
                 chain=((255, 300), (258, 355), 0.55)),
    'walk': dict(pelvis=((265, 300), (262, 262), 1), chest=((262, 262), (245, 185), 1.3), head=((310, 170), (330, 130), 0.8),
                 hair1=((270, 95), (185, 105), 1.2), hair2=((185, 105), (125, 150), 0.6),
                 uarmR=((315, 220), (340, 258), 0.8), farmR=((340, 258), (385, 262), 0.9), uarmL=((150, 180), (125, 235), 1.0), farmL=((125, 235), (215, 275), 0.8),
                 thighL=((220, 310), (140, 355), 1), shinL=((140, 355), (105, 425), 1.2), thighR=((300, 310), (350, 360), 1), shinR=((350, 360), (410, 415), 1.3),
                 chain=((265, 300), (268, 355), 0.55)),
    'punch': dict(pelvis=((283, 300), (280, 262), 1), chest=((280, 262), (285, 185), 1.3), head=((300, 165), (322, 128), 0.8),
                  hair1=((275, 105), (190, 115), 1.2), hair2=((190, 115), (110, 170), 0.6),
                  uarmR=((330, 190), (420, 182), 1.0), farmR=((420, 182), (520, 176), 1.1), uarmL=((195, 205), (140, 235), 0.9), farmL=((140, 235), (110, 262), 0.8),
                  thighL=((225, 300), (140, 335), 1), shinL=((140, 335), (105, 420), 1.2), thighR=((335, 300), (400, 330), 1), shinR=((400, 330), (445, 420), 1.2),
                  chain=((290, 300), (292, 360), 0.55)),
    'palm': dict(pelvis=((330, 280), (330, 250), 1), chest=((330, 250), (300, 170), 1.3), head=((375, 160), (395, 120), 0.8),
                 hair1=((330, 90), (250, 110), 1.2), hair2=((250, 110), (200, 170), 0.6),
                 uarmR=((350, 160), (420, 190), 0.9), farmR=((420, 190), (520, 170), 1.1), uarmL=((285, 180), (370, 210), 1.0), farmL=((370, 210), (480, 215), 0.9),
                 thighL=((300, 300), (210, 330), 1), shinL=((210, 330), (110, 420), 1.2), thighR=((385, 300), (440, 320), 1), shinR=((440, 320), (455, 420), 1.2),
                 chain=((345, 290), (350, 355), 0.55)),
    'grab': dict(pelvis=((320, 285), (318, 250), 1), chest=((318, 250), (305, 170), 1.3), head=((370, 165), (392, 125), 0.8),
                 hair1=((330, 85), (240, 105), 1.2), hair2=((240, 105), (170, 160), 0.6),
                 uarmR=((420, 140), (470, 120), 0.9), farmR=((470, 120), (545, 95), 1.1), uarmL=((240, 185), (200, 210), 0.9), farmL=((200, 210), (125, 245), 1.1),
                 thighL=((280, 300), (190, 335), 1), shinL=((190, 335), (105, 420), 1.2), thighR=((385, 300), (455, 320), 1), shinR=((455, 320), (465, 420), 1.2),
                 chain=((335, 290), (335, 355), 0.55)),
    'hit': dict(pelvis=((320, 260), (300, 225), 1), chest=((300, 225), (230, 150), 1.3), head=((215, 125), (190, 85), 0.8),
                hair1=((160, 90), (110, 130), 1.2), hair2=((110, 130), (85, 190), 0.6),
                uarmR=((330, 170), (370, 190), 0.9), farmR=((370, 190), (440, 165), 1.1), uarmL=((155, 190), (135, 245), 0.9), farmL=((135, 245), (115, 310), 1.1),
                thighL=((270, 285), (245, 345), 1), shinL=((245, 345), (165, 430), 1.2), thighR=((365, 280), (425, 335), 1), shinR=((425, 335), (400, 430), 1.2),
                chain=((320, 250), (330, 315), 0.55)),
}
KIDS = dict(pelvis=['chest', 'chain'], chest=['head', 'uarmR', 'uarmL'], head=['hair1'], hair1=['hair2'], uarmR=['farmR'], uarmL=['farmL'], thighL=['shinL'], thighR=['shinR'])
ORDER = ['pelvis', 'chest', 'head', 'hair1', 'hair2', 'uarmR', 'farmR', 'uarmL', 'farmL', 'thighL', 'shinL', 'thighR', 'shinR', 'chain']
K, REACH = {}, {}
for d, rig in RIG_PX.items():
    ax, ay = META[d]['anchor']
    K[d] = {b: [h[0] - ax, ay - h[1], t[0] - ax, ay - t[1]] for b, (h, t, r) in rig.items()}
    REACH[d] = {b: r for b, (h, t, r) in rig.items()}


def tree(b):
    out = [b]
    for k in KIDS.get(b, []):
        out += tree(k)
    return out


def mod(pose, ops):
    """Forward kinematics on a pose. ops: {bone: dict(rot=deg clockwise, dx=, dz=)}; children follow."""
    P = copy.deepcopy(pose)
    for b in ORDER:
        o = ops.get(b)
        if not o:
            continue
        dx, dz, rot = o.get('dx', 0), o.get('dz', 0), -math.radians(o.get('rot', 0))
        px, pz = P[b][0], P[b][1]
        c, s = math.cos(rot), math.sin(rot)
        for k in tree(b):
            q = P[k]
            for i in (0, 2):
                x, z = q[i] - px, q[i + 1] - pz
                q[i], q[i + 1] = px + x * c - z * s + dx, pz + x * s + z * c + dz
        if b == 'pelvis':       # the hips carry the tops of the thighs; the knees give half way, the boots stay put
            for sd in 'LR':
                P['thigh' + sd][0] += dx; P['thigh' + sd][1] += dz
                P['thigh' + sd][2] += dx * .5; P['thigh' + sd][3] += dz * .5
                P['shin' + sd][0] += dx * .5; P['shin' + sd][1] += dz * .5
    return P


def lerp_ops(A, B, t):
    out = {}
    for b in set(A) | set(B):
        a, c = A.get(b, {}), B.get(b, {})
        out[b] = {k: a.get(k, 0) + (c.get(k, 0) - a.get(k, 0)) * t for k in set(a) | set(c)}
    return out


def lerp_pose(A, B, t):
    """Blend two skeletons: joints slide in straight lines, bones turn and change length smoothly."""
    out = {}
    for b in ORDER:
        a, c = A[b], B[b]
        hx, hz = a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t
        va, vc = (a[2] - a[0], a[3] - a[1]), (c[2] - c[0], c[3] - c[1])
        aa, ac = math.atan2(va[1], va[0]), math.atan2(vc[1], vc[0])
        dd = (ac - aa + math.pi) % math.tau - math.pi
        ln = math.hypot(*va) + (math.hypot(*vc) - math.hypot(*va)) * t
        ang = aa + dd * t
        out[b] = [hx, hz, hx + math.cos(ang) * ln, hz + math.sin(ang) * ln]
    return out


sm = lambda t: t * t * (3 - 2 * t)
one = lambda d, pose: [[d, pose, 1.0]]
still = lambda d, ops=None: one(d, mod(K[d], ops or {}))


def tween(d, A, B, n, ease=sm, ends=(False, True)):
    """n frames of drawing d moving from ops A to ops B."""
    ts = [(i + (0 if ends[0] else 1)) / (n - 1 + (0 if ends[0] else 1) + (0 if ends[1] else 1)) for i in range(n)] if n > 1 else [1.0]
    return [still(d, lerp_ops(A, B, ease(t))) for t in ts]


def morph(dA, opsA, dB, opsB, n, ease=sm):
    """n in-between frames from (drawing A, ops A) to (drawing B, ops B): each is bent toward the other's skeleton and they swap at the half-way point, where the two shapes agree best."""
    PA, PB = mod(K[dA], opsA), mod(K[dB], opsB)
    out = []
    for i in range(n):
        t = ease((i + 1) / (n + 1))
        P = lerp_pose(PA, PB, t)
        out.append(one(dA if t < 0.5 else dB, P))      # a clean cut at the half-way skeleton: a 50/50 mix of two paintings only ever looks like a double exposure
    return out


def lag(v):   # hair and chain trail behind a body moving at speed v (+ = forward)
    return dict(hair1=dict(rot=-6 * v), hair2=dict(rot=-10 * v), chain=dict(rot=9 * v))


def J(*ds):
    out = {}
    for d in ds:
        for b, o in d.items():
            out.setdefault(b, {})
            for k, v in o.items():
                out[b][k] = out[b].get(k, 0) + v
    return out


S = math.sin
A = {}
# ---- idle: 12 frames, breathing
fr = []
for i in range(12):
    p = math.tau * i / 12
    fr.append(still('idle', {'pelvis': dict(dz=-2.4 * S(p), dx=0.8 * S(p - .4)), 'chest': dict(rot=1.3 * S(p - .3), dz=-1.6 * S(p)), 'head': dict(rot=1.6 * S(p - .9)),
                             'hair1': dict(rot=-3 * S(p - 1)), 'hair2': dict(rot=-5 * S(p - 1.7)), 'uarmR': dict(rot=-2.2 * S(p - .6)), 'farmR': dict(rot=-4.5 * S(p - 1.3)),
                             'uarmL': dict(rot=1.4 * S(p - .5)), 'chain': dict(rot=5 * S(p - 1.6))}))
A['idle'] = fr
# ---- walk: 12 frames. plant -> stride -> plant
dip, up = {'pelvis': dict(dz=-4)}, {'pelvis': dict(dz=3)}
A['walk'] = ([still('idle', dip)] + morph('idle', dip, 'walk', J(up, lag(.6)), 3) + [still('walk', J(up, lag(.6))), still('walk', J({'pelvis': dict(dz=1, dx=3)}, lag(.3))), still('walk', J({'pelvis': dict(dz=-2, dx=4)}, lag(-.3)))]
             + morph('walk', J({'pelvis': dict(dz=-2, dx=4)}, lag(-.3)), 'idle', J(dip, lag(-.5)), 3) + [still('idle', J({'pelvis': dict(dz=-5)}, lag(-.2))), still('idle', {'pelvis': dict(dz=-4.5)})])
# ---- light punch: a quick clawing jab off the lead hand
wind = {'chest': dict(rot=-3), 'uarmR': dict(dx=-9, rot=4), 'farmR': dict(dx=-7)}
hitp = J({'pelvis': dict(dx=5), 'chest': dict(rot=5), 'uarmR': dict(dx=12, rot=-10), 'farmR': dict(dx=24, rot=-9)}, lag(.8))
A['lp'] = [still('idle')] + tween('idle', {}, wind, 1) + tween('idle', wind, hitp, 2, ease=lambda t: t ** .6) + [still('idle', J(hitp, {'farmR': dict(dx=-3)}, lag(-1)))] + tween('idle', hitp, {}, 3, ends=(False, False))
# ---- medium punch: both hands shoved out
over = J({'pelvis': dict(dx=4), 'chest': dict(rot=3), 'farmR': dict(dx=10), 'farmL': dict(dx=10)}, lag(1))
A['mp'] = ([still('idle', {'pelvis': dict(dx=-3), 'chest': dict(rot=-3)})] + morph('idle', {'pelvis': dict(dx=-3), 'chest': dict(rot=-3)}, 'palm', over, 3) + [still('palm', over), still('palm', lag(-.6)), still('palm', J({'pelvis': dict(dx=-2)}, lag(-.2)))]
           + morph('palm', {'pelvis': dict(dx=-2)}, 'idle', {}, 3))
# ---- heavy punch (Hammer Hook): coil, swing through, settle, recover
w1 = {'pelvis': dict(dx=-8, dz=-3), 'chest': dict(rot=-7), 'head': dict(rot=3), 'uarmR': dict(rot=20, dx=-12), 'farmR': dict(rot=14), 'uarmL': dict(rot=-5), 'chain': dict(rot=-10)}
ov = J({'pelvis': dict(dx=6), 'chest': dict(rot=4), 'head': dict(rot=-2), 'uarmR': dict(dx=6), 'farmR': dict(dx=12, rot=-1.5), 'uarmL': dict(rot=4)}, lag(1.4))
A['hp'] = (tween('idle', {}, w1, 3) + morph('idle', w1, 'punch', ov, 3, ease=lambda t: t ** 1.6) + [still('punch', ov), still('punch', lag(.3)), still('punch', J({'pelvis': dict(dx=-2), 'chest': dict(rot=-1.5), 'farmR': dict(dx=-5)}, lag(-.9))),
            still('punch', J({'pelvis': dict(dx=-5), 'chest': dict(rot=-4), 'head': dict(rot=1.5), 'uarmR': dict(rot=3), 'farmR': dict(dx=-12, rot=3)}, lag(-.4)))]
           + morph('punch', {'pelvis': dict(dx=-5), 'chest': dict(rot=-4), 'uarmR': dict(rot=3), 'farmR': dict(dx=-12, rot=3)}, 'idle', {}, 4))


# ---- kicks: the stride drawing, the lead boot driven up and out
def kick(th, sh, lean, back):
    return J({'pelvis': dict(dx=-back), 'chest': dict(rot=-lean), 'head': dict(rot=lean * .5), 'thighR': dict(rot=-th), 'shinR': dict(rot=-sh), 'uarmL': dict(rot=lean * .8)}, lag(.8))


k1, k2, k3 = kick(12, 14, 3, 2), kick(26, 30, 7, 5), kick(40, 46, 13, 9)
A['lk'] = [still('idle')] + morph('idle', {}, 'walk', k1, 2) + [still('walk', k1), still('walk', J(k1, {'shinR': dict(rot=3)}, lag(-1)))] + morph('walk', k1, 'idle', {}, 2)
A['mk'] = [still('idle', {'pelvis': dict(dz=-3)})] + morph('idle', {'pelvis': dict(dz=-3)}, 'walk', k2, 3) + [still('walk', J(k2, {'shinR': dict(rot=-5)})), still('walk', k2), still('walk', J(k2, {'shinR': dict(rot=6)}, lag(-1)))] + morph('walk', k2, 'idle', {}, 3)
A['hk'] = (tween('idle', {}, {'pelvis': dict(dz=-6, dx=-4), 'chest': dict(rot=4)}, 2) + morph('idle', {'pelvis': dict(dz=-6, dx=-4), 'chest': dict(rot=4)}, 'walk', k3, 3, ease=lambda t: t ** 1.4)
           + [still('walk', J(k3, {'shinR': dict(rot=-8)})), still('walk', k3), still('walk', J(k3, {'shinR': dict(rot=5)}, lag(-1.2))), still('walk', J(kick(30, 30, 9, 6), lag(-.6)))] + morph('walk', kick(30, 30, 9, 6), 'idle', {}, 4))
# ---- Palm Bomber (special): arms drawn right back, then both palms driven through
pw = {'pelvis': dict(dx=-9, dz=-5), 'chest': dict(rot=-8), 'head': dict(rot=4), 'uarmR': dict(rot=24, dx=-14), 'farmR': dict(rot=18), 'uarmL': dict(rot=-8, dx=-6), 'chain': dict(rot=-12)}
pv = J({'pelvis': dict(dx=12), 'chest': dict(rot=5), 'farmR': dict(dx=16), 'farmL': dict(dx=14), 'head': dict(rot=-2)}, lag(1.6))
A['palm'] = (tween('idle', {}, pw, 4) + morph('idle', pw, 'palm', pv, 3, ease=lambda t: t ** 1.7) + [still('palm', pv), still('palm', J({'pelvis': dict(dx=8)}, lag(.4))), still('palm', J({'pelvis': dict(dx=5), 'farmR': dict(dx=-4), 'farmL': dict(dx=-4)}, lag(-1))),
              still('palm', J({'pelvis': dict(dx=2), 'chest': dict(rot=-2)}, lag(-.5)))] + morph('palm', {'pelvis': dict(dx=2), 'chest': dict(rot=-2)}, 'idle', {}, 4))
# ---- command grab: lunge with both arms wide, then clamp them shut
gr = J({'pelvis': dict(dx=8), 'farmR': dict(dx=8, rot=-4), 'farmL': dict(dx=-6)}, lag(1.2))
cl = J({'pelvis': dict(dx=10, dz=-3), 'chest': dict(rot=7), 'uarmR': dict(rot=34), 'farmR': dict(rot=28), 'uarmL': dict(rot=-30), 'farmL': dict(rot=-26), 'head': dict(rot=-3)}, lag(-.5))
A['grab'] = (tween('idle', {}, {'pelvis': dict(dz=-6, dx=-3), 'chest': dict(rot=-3)}, 2) + morph('idle', {'pelvis': dict(dz=-6, dx=-3), 'chest': dict(rot=-3)}, 'grab', gr, 3) + [still('grab', gr)] + tween('grab', gr, cl, 3, ease=lambda t: t ** 1.5)
             + [still('grab', J(cl, {'chest': dict(rot=-1.5)}))] + morph('grab', cl, 'idle', {}, 4))
# ---- hit: snapped back, then gathering himself
hb = J({'chest': dict(rot=-6), 'head': dict(rot=-5), 'pelvis': dict(dx=-5)}, lag(-1.5))
A['hit'] = morph('idle', {}, 'hit', hb, 2, ease=lambda t: t ** .7) + [still('hit', hb), still('hit', lag(.6)), still('hit', J({'chest': dict(rot=2)}, lag(.3)))] + morph('hit', {'chest': dict(rot=2)}, 'idle', {}, 3)
# ---- Super Art: a roar with head thrown back, a lunge that seizes, and a hammer blow through
roar = J({'chest': dict(rot=4), 'pelvis': dict(dz=4)}, lag(-.8))
A['super'] = (tween('idle', {}, {'pelvis': dict(dz=-7), 'chest': dict(rot=5)}, 2) + morph('idle', {'pelvis': dict(dz=-7), 'chest': dict(rot=5)}, 'hit', roar, 3)
              + [still('hit', J(roar, {'head': dict(rot=k), 'uarmR': dict(rot=-k * 2), 'uarmL': dict(rot=k * 2), 'hair1': dict(rot=k * 3)})) for k in (-3, 3, -2)]
              + morph('hit', roar, 'grab', gr, 3, ease=lambda t: t ** 1.5) + [still('grab', gr)] + tween('grab', gr, cl, 2, ease=lambda t: t ** 1.5)
              + morph('grab', cl, 'punch', ov, 3, ease=lambda t: t ** 1.6) + [still('punch', ov), still('punch', lag(.3)), still('punch', J({'pelvis': dict(dx=-3), 'chest': dict(rot=-3), 'farmR': dict(dx=-8)}, lag(-.9)))]
              + morph('punch', {'pelvis': dict(dx=-3), 'chest': dict(rot=-3), 'farmR': dict(dx=-8)}, 'idle', {}, 4))

spec = dict(canvas=[800, 620], anchor=[400, 572],
            drawings={d: dict(file='pp2_%s.png' % d, size=META[d]['size'], anchor=META[d]['anchor'], bones={b: K[d][b] + [REACH[d][b]] for b in ORDER}) for d in K},
            anims=A)
json.dump(spec, open(OUT, 'w'))
print({k: len(v) for k, v in A.items()}, 'renders', sum(len(p) for v in A.values() for p in v))
