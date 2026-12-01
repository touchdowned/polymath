"""Sprite studio, step 1: sculpt the four fighter bodies.

Takes the MakeHuman base mesh, skeleton and shape targets (all released CC0: https://github.com/makehumancommunity/makehuman)
and blends the shape targets into four different builds. Writes one JSON per fighter with the skinned mesh that
render.html poses and draws. Usage:  python3 build_bodies.py /path/to/makehuman/makehuman/data  out_dir
"""
import json, os, sys, math
import numpy as np
D, OUT = sys.argv[1], sys.argv[2]
T = os.path.join(D, 'targets')

def load_obj():
    V, F, g = [], [], ''
    for ln in open(os.path.join(D, '3dobjs', 'base.obj')):
        if ln.startswith('v '): V.append([float(a) for a in ln.split()[1:4]])
        elif ln.startswith('g '): g = ln.split()[1]
        elif ln.startswith('f '): F.append((g, [int(a.split('/')[0]) - 1 for a in ln.split()[1:]]))
    return np.array(V), F
def target(path):
    idx, off = [], []
    for ln in open(os.path.join(T, path + '.target')):
        if ln.startswith('#') or not ln.strip(): continue
        a = ln.split(); idx.append(int(a[0])); off.append([float(a[1]), float(a[2]), float(a[3])])
    if not idx: print('  (empty target)', path)
    return np.array(idx, dtype=int), np.array(off, dtype=float).reshape(-1, 3)

BASE, FACES = load_obj()
SK = json.load(open(os.path.join(D, 'rigs', 'default.mhskel')))
WT = json.load(open(os.path.join(D, 'rigs', 'default_weights.mhw')))['weights']
M = 'macrodetails/'
# shape recipes: target -> weight.  More muscle, a deeper V and thicker limbs as the fighters get bigger.
BUILDS = {
  'ace':  {M+'universal-male-young-maxmuscle-averageweight': .9, M+'proportions/male-young-maxmuscle-averageweight-idealproportions': .6,
           'torso/torso-vshape-incr': .5, 'torso/torso-muscle-pectoral-incr': .5, 'measure/measure-upperarm-circ-incr': .3},
  'jab':  {M+'universal-male-young-maxmuscle-averageweight': .65, M+'universal-male-young-averagemuscle-minweight': .35, M+'proportions/male-young-maxmuscle-averageweight-idealproportions': .6,
           'torso/torso-vshape-incr': .4, 'torso/torso-muscle-pectoral-incr': .3},
  'coach':{M+'universal-male-young-maxmuscle-averageweight': 1.0, M+'proportions/male-young-maxmuscle-averageweight-idealproportions': 1.0,
           'torso/torso-vshape-incr': 1.0, 'torso/torso-muscle-pectoral-incr': 1.0, 'torso/torso-muscle-dorsi-incr': 1.0, 'measure/measure-upperarm-circ-incr': 1.0,
           'measure/measure-thigh-circ-incr': .7, 'measure/measure-calf-circ-incr': .6, 'measure/measure-neck-circ-incr': .9, 'measure/measure-shoulder-dist-incr': .5},
  'tank': {M+'universal-male-young-maxmuscle-maxweight': .55, M+'universal-male-young-maxmuscle-averageweight': .45, M+'proportions/male-young-maxmuscle-averageweight-uncommonproportions': .3,
           'torso/torso-vshape-incr': .8, 'torso/torso-muscle-pectoral-incr': 1.2, 'torso/torso-muscle-dorsi-incr': 1.2, 'torso/torso-scale-horiz-incr': .6, 'measure/measure-upperarm-circ-incr': 1.4,
           'measure/measure-thigh-circ-incr': 1.0, 'measure/measure-calf-circ-incr': 1.0, 'measure/measure-neck-circ-incr': 1.2, 'measure/measure-shoulder-dist-incr': .9, 'measure/measure-wrist-circ-incr': 1.0},
}
HEADISH = ('head', 'jaw', 'eye', 'tongue', 'oris', 'oculi', 'levator', 'orbicularis', 'risorius', 'zygomaticus', 'temporalis', 'special')
def region(name):
    if name.startswith(HEADISH): return 'head'
    if name.startswith(('foot', 'toe')): return 'shoe'
    if name.startswith(('upperleg', 'lowerleg', 'pelvis', 'root')): return 'pants'
    if name.startswith(('spine', 'breast', 'clavicle')): return 'top'
    if name.startswith('wrist') or name.startswith('lowerarm02'): return 'wrap'
    if name.startswith(('finger', 'metacarpal')): return 'hand'
    return 'skin'
# bulk: how much thicker than the sculpt each part is made (arms, legs, torso width, torso depth, hands and feet)
BULK = {'ace': (1.5, 1.38, 1.18, 1.2, 1.35), 'jab': (1.4, 1.3, 1.13, 1.15, 1.32), 'coach': (1.5, 1.36, 1.22, 1.25, 1.35), 'tank': (1.85, 1.65, 1.42, 1.5, 1.6)}
# head: overall size, extra height, how much wider the top is than the jaw, colour of the back of the head, source picture and crop
HEAD = {'ace': (1.12, 1.06, 1.2, '#1c120a', 'logo-full.png', (0, 75, 402, 455)), 'jab': (1.12, 1.0, 1.08, '#17130f', 'boss-miss.png', (62, 0, 193, 112)),
        'tank': (1.1, 1.08, 1.0, '#dcae84', 'boss-hard.png', (70, 0, 390, 455)), 'coach': (1.12, 1.06, 1.2, '#6a4636', 'coach.png', (95, 0, 305, 255))}
TINT = {'tank': (0xe3, 0xb9, 0x8f)}      # the Stumper's picture is a white line drawing: tint it to his skin tone
ASSETS = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'app', 'assets')
def face_texture(ch):
    """the app character's face, with its colours spread into the transparent corners so the head has no holes"""
    from PIL import Image, ImageFilter
    _, _, _, _, src, box = HEAD[ch]
    im = Image.open(os.path.join(ASSETS, src)).convert('RGBA').crop(box); im = im.crop(im.getbbox()); im = im.resize((max(8, round(im.width * 160 / im.height)), 160), Image.LANCZOS)
    a = np.array(im).astype(float); rgb, al = a[..., :3], a[..., 3:] / 255
    for _ in range(60):          # grow the colours outward
        m = al[..., 0] > .5
        if m.all(): break
        acc = np.zeros_like(rgb); cnt = np.zeros(al.shape)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            acc += np.roll(rgb * m[..., None], (dy, dx), (0, 1)); cnt += np.roll(m[..., None].astype(float), (dy, dx), (0, 1))
        grow = (~m) & (cnt[..., 0] > 0); rgb[grow] = (acc / np.maximum(cnt, 1))[grow]; al[grow] = 1
    if ch in TINT: rgb = rgb * (np.array(TINT[ch]) / 255.0)
    from PIL import ImageEnhance
    face = ImageEnhance.Contrast(Image.fromarray(rgb.astype('uint8'))).enhance(1.3)          # fewer, bolder tones so the face survives being shrunk to a few pixels
    face.quantize(colors=10, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGB').save(os.path.join(OUT, ch + '_face.png'))
REG = ['skin', 'top', 'pants', 'shoe', 'wrap', 'hand', 'head', 'belt']

MALE = {M+'caucasian-male-young': 1/3, M+'asian-male-young': 1/3, M+'african-male-young': 1/3}   # the adult male body the muscle targets build on
for ch, recipe in BUILDS.items():
    V = BASE.copy(); recipe = dict(MALE, **recipe)
    for t, w in recipe.items():
        idx, off = target(t); V[idx] += off * w
    names = list(SK['bones'].keys()); face_texture(ch)
    # parents first
    order, seen = [], set()
    def add(n):
        if n in seen: return
        p = SK['bones'][n]['parent']
        if p: add(p)
        seen.add(n); order.append(n)
    for n in names: add(n)
    jp = lambda key: V[SK['joints'][key]].mean(axis=0)
    bones = [{'name': n, 'parent': (order.index(SK['bones'][n]['parent']) if SK['bones'][n]['parent'] else -1),
              'head': jp(SK['bones'][n]['head']).round(4).tolist(), 'tail': jp(SK['bones'][n]['tail']).round(4).tolist()} for n in order]
    nV = len(V); W = [[] for _ in range(nV)]
    for b, lst in WT.items():
        if b not in order: continue
        bi = order.index(b)
        for vi, w in lst: W[vi].append((w, bi))
    # ---- bulk: push every vertex away from the bones it follows ----
    ga, gl, gx, gz, gh = BULK[ch]; BH = {b['name']: (np.array(b['head']), np.array(b['tail'])) for b in bones}
    def kind(n):
        if n.startswith(HEADISH) or n.startswith('neck'): return None
        if n.startswith(('upperarm', 'lowerarm', 'shoulder')): return ('axis', ga)
        if n.startswith(('upperleg', 'lowerleg')): return ('axis', gl)
        if n.startswith(('wrist', 'finger', 'metacarpal')): return ('point', gh, 'wrist' + n[-2:])
        if n.startswith(('foot', 'toe')): return ('foot', gh, 'foot' + n[-2:])
        return ('torso', gx, gz)
    V0 = V.copy()
    for vi in range(nV):
        if not W[vi]: continue
        tot = sum(w for w, _ in W[vi]); d = np.zeros(3); v = V0[vi]
        for w, bi in W[vi]:
            k = kind(order[bi])
            if not k: continue
            h, t = BH[order[bi]]
            if k[0] == 'axis':
                ax = t - h; ax /= np.linalg.norm(ax); r = (v - h) - ax * np.dot(v - h, ax); nv = v + r * (k[1] - 1)
            elif k[0] == 'point': c = BH[k[2]][0]; nv = c + (v - c) * k[1]
            elif k[0] == 'foot': c = BH[k[2]][0]; nv = np.array([c[0] + (v[0] - c[0]) * k[1], v[1], c[2] + (v[2] - c[2]) * k[1]])
            else: nv = np.array([v[0] * k[1], v[1], h[2] + (v[2] - h[2]) * k[2]])
            d += (nv - v) * w / tot
        V[vi] = v + d
    for b in bones:             # finger and toe joints follow their hand or foot
        k = kind(b['name'])
        if k and k[0] in ('point', 'foot') and not b['name'].startswith(('wrist', 'foot')):
            c = BH[k[2]][0]
            for key in ('head', 'tail'):
                p = np.array(b[key]); p = c + (p - c) * k[1] if k[0] == 'point' else np.array([c[0] + (p[0] - c[0]) * k[1], p[1], c[2] + (p[2] - c[2]) * k[1]]); b[key] = p.round(4).tolist()
    # ---- head: sized and shaped to the character's picture ----
    S, sy, bulge, back, _, _ = HEAD[ch]; hc = np.array(bones[order.index('head')]['head']); hw = np.zeros(nV)
    for vi in range(nV):
        tot = sum(w for w, _ in W[vi]) or 1; hw[vi] = sum(w for w, bi in W[vi] if order[bi].startswith(HEADISH)) / tot
    hv = np.where(hw > .5)[0]; y0, y1 = V[hv, 1].min(), V[hv, 1].max()
    for vi in np.where(hw > 0)[0]:
        v = V[vi]; t = np.clip((v[1] - y0) / (y1 - y0), 0, 1); wdt = S * (1 + (bulge - 1) * t * t)
        nv = np.array([v[0] * wdt, hc[1] + (v[1] - hc[1]) * S * sy, hc[2] + (v[2] - hc[2]) * wdt * (1 - .12 * (bulge - 1) * t)]); V[vi] = v + (nv - v) * hw[vi]
    hb = (V[hv, 0].min(), V[hv, 0].max(), V[hv, 1].min(), V[hv, 1].max())
    # ---- cloth: trousers hang loose and bunch into folds at the knee and ankle; the top creases at the waist ----
    for vi in range(nV):
        if not W[vi]: continue
        tot = sum(w for w, _ in W[vi]); v = V[vi]; d = np.zeros(3)
        for w, bi in W[vi]:
            n = order[bi]
            if not n.startswith(('upperleg', 'lowerleg', 'spine05', 'spine04')): continue
            h, t = BH[n]; ax = t - h; L = np.linalg.norm(ax); ax /= L; u = np.clip(np.dot(v - h, ax) / L, 0, 1); r = (v - h) - ax * np.dot(v - h, ax); rn = np.linalg.norm(r) + 1e-6
            if n.startswith('upperleg'): loose, fold = .10 + .10 * u, .09 * math.exp(-((u - .92) / .12) ** 2) * math.sin(u * 46)
            elif n.startswith('lowerleg'): loose, fold = .20 + .16 * u, .11 * (math.exp(-((u - .08) / .12) ** 2) + math.exp(-((u - .9) / .1) ** 2)) * math.sin(u * 52)
            else: loose, fold = .0, .07 * math.sin(u * 30)
            d += (r / rn) * (loose + fold) * w / tot
        V[vi] = v + d
    faces = [f for g, f in FACES if not g.startswith(('helper', 'joint'))]
    used = sorted({v for f in faces for v in f}); remap = {v: i for i, v in enumerate(used)}
    si, sw, reg = [], [], []
    for v in used:
        ws = sorted(W[v], reverse=True)[:4] or [(1.0, 0)]
        tot = sum(w for w, _ in ws); ws = [(w / tot, b) for w, b in ws] + [(0, 0)] * (4 - len(ws))
        si += [b for _, b in ws]; sw += [round(w, 4) for w, _ in ws]
        acc = {}
        for w, b in ws: acc[region(order[b])] = acc.get(region(order[b]), 0) + w
        reg.append(max(acc, key=acc.get))
    P = V[used]
    # belt: a band just above the hips
    pel = np.array(bones[order.index('spine05')]['head']); top = np.array(bones[order.index('spine04')]['head'])
    for i in range(len(used)):
        if reg[i] in ('top', 'pants') and pel[1] - .15 < P[i][1] < pel[1] + (top[1] - pel[1]) * .55 + .25: reg[i] = 'belt'
    uv = []
    for i in range(len(used)): uv += [round(float(np.clip((P[i][0] - hb[0]) / (hb[1] - hb[0]), 0, 1)), 4), round(float(np.clip((P[i][1] - hb[2]) / (hb[3] - hb[2]), 0, 1)), 4)]
    tris, face_tris = [], []          # face_tris: the front of the head, which carries the picture
    for f in faces:
        f = [remap[v] for v in f]; hd = sum(reg[v] == 'head' for v in f) == len(f)
        nrm = np.cross(P[f[1]] - P[f[0]], P[f[2]] - P[f[0]]); front = hd and nrm[2] / (np.linalg.norm(nrm) + 1e-9) > -.25
        (face_tris if front else tris).extend([f[0], f[1], f[2]] + ([f[0], f[2], f[3]] if len(f) == 4 else []))
    json.dump({'verts': P.round(4).flatten().tolist(), 'tris': tris, 'faceTris': face_tris, 'uv': uv, 'headBack': HEAD[ch][3], 'skinIndex': si, 'skinWeight': sw, 'region': [REG.index(r) for r in reg], 'regions': REG, 'bones': bones},
              open(os.path.join(OUT, ch + '_body.json'), 'w'), separators=(',', ':'))
    print(ch, 'verts', len(used), 'tris', len(tris) // 3, 'height', round(float(P[:, 1].max() - P[:, 1].min()), 2), 'shoulder width', round(float(np.ptp(P[[i for i in range(len(used)) if reg[i]=="skin"], 0])), 2))
