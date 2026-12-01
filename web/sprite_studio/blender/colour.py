"""Turn Blender's ID renders into coloured sprites.

python3 colour.py <id.png> <fighter> <palette index> <out.png>
The ID image stores, per pixel: red = material id, green = light tone (shadow / mid / light / rim), black = ink line.
Each fighter's colourway comes from CHARS[...].pal in app/fighter.js:  [skin, top, pants, accent, dark].
Shadows lean cool and lights lean warm, the way arcade sprites were painted; ink lines take a deep shade of the
colour they sit on instead of flat black.
"""
import sys, json, subprocess, os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, '..', '..', '..', 'app', 'fighter.js')
HAIR = {'ace': '#1d1410', 'jab': '#e0a040', 'coach': '#2b2228', 'tank': '#6b3418', 'eum': '#3a2a1c', 'base': '#2a2018'}
IRIS = {'tank': '#6a4a20', 'eum': '#3f6a4a', 'coach': '#4a7fb5'}
METAL = {'eum': '#c08a3e', 'tank': '#7b7d86'}
LEATHER = {'tank': '#5e3d28'}
# the high-res look repaints a fighter's first colourway without touching the game's palette table
LOOK = {'tank': ['#de8d55', '#1f7a6d', '#262b3a', '#f0a81e', '#1a1a1a']}                      # bronze
EXTRA = {'eum': [['#b98058', '#a3262b', '#5a4632', '#cfc3a6', '#4a2f1c']],
         'base': [['#c08a60', '#3a4a66', '#3a4a66', '#d8d2c4', '#2a2a34']]}   # fighters not yet in the game
REG = dict(skin=1, top=2, pants=3, accent=4, dark=5, hair=6, eye=7, metal=8, glow=9, top2=10, sole=11, white=12, iris=13, leather=14)


def hexc(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def palettes():
    js = subprocess.run(['node', '-e', "const F=require(%r);const o={};for(const c in F.CHARS)o[c]=F.CHARS[c].pal;console.log(JSON.stringify(o))" % APP],
                        capture_output=True, text=True, check=True).stdout
    d = json.loads(js)
    d.update({k: v for k, v in EXTRA.items() if k not in d})
    for k, v in LOOK.items():
        d[k] = [v] + list(d[k][1:])
    return d


def to_lin(v):
    v = v / 255.0
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def bases(ch, pal):
    p = [hexc(x) for x in pal]
    dark = np.maximum(p[4], hexc('#2b2b36'))
    b = {REG['skin']: p[0], REG['top']: p[1], REG['pants']: p[2], REG['accent']: p[3], REG['dark']: dark,
         REG['hair']: hexc(HAIR[ch]), REG['eye']: hexc('#1a0f14'), REG['metal']: hexc(METAL.get(ch, '#b9bfcc')),
         REG['glow']: p[3] * 0.4 + 255 * 0.6, REG['white']: hexc('#efe6da'), REG['iris']: hexc(IRIS.get(ch, '#5a3a22')), REG['top2']: p[1] * 0.55 + dark * 0.2, REG['sole']: dark, REG['leather']: hexc(LEATHER.get(ch, '#5e3d28'))}
    return b


COOL, WARM, RIMC, DEEP = hexc('#2c2350'), hexc('#fff1c8'), hexc('#fff8e8'), hexc('#1c1020')


def tones(c):
    """shadow, mid, light, rim for one base colour"""
    sh = c * 0.4 * 0.8 + DEEP * 0.2          # deep, near-black shadow shapes
    li = np.minimum(255, c * 1.25 * 0.85 + WARM * 0.15 + 10)
    rim = c * 0.45 + RIMC * 0.55
    return [sh, c, li, rim]


def colour(idimg, ch, pal):
    a = np.array(idimg.convert('RGBA')).astype(np.int32)
    h, w = a.shape[:2]
    op = a[..., 3] > 0
    ink = op & (a[..., 0] < 24) & (a[..., 1] < 24)
    reg = np.rint(to_lin(a[..., 0]) * 16).astype(np.int32)
    ton = np.clip(np.rint((to_lin(a[..., 1]) - 0.2) / 0.2), 0, 3).astype(np.int32)
    B = bases(ch, pal)
    out = np.zeros((h, w, 4), np.uint8)
    T = {r: tones(c) for r, c in B.items()}
    for r, tl in T.items():
        for t in range(4):
            m = op & ~ink & (reg == r) & (ton == t)
            out[m, :3] = np.clip(tl[t], 0, 255)
            out[m, 3] = 255
    unknown = op & ~ink & (out[..., 3] == 0)
    out[unknown] = (255, 0, 255, 255)
    # ink: a deep shade of whatever it sits on
    regs = np.where(op & ~ink, reg, -1)
    pad = np.pad(regs, 1, constant_values=-1)
    neigh = np.stack([pad[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], -1)
    for y, x in zip(*np.nonzero(ink)):
        n = neigh[y, x]
        n = n[n >= 0]
        if len(n):
            vals, cnt = np.unique(n, return_counts=True)
            c = B.get(int(vals[cnt.argmax()]), hexc('#201828'))
            out[y, x, :3] = np.clip(c * 0.28 + COOL * 0.12, 0, 255)
        else:
            out[y, x, :3] = (24, 16, 32)
        out[y, x, 3] = 255
    # a one-pixel outline round the whole figure wherever the ink didn't reach
    al = out[..., 3] > 0
    pa = np.pad(al, 1)
    edge = ~al & (pa[:-2, 1:-1] | pa[2:, 1:-1] | pa[1:-1, :-2] | pa[1:-1, 2:])
    out[edge] = (22, 14, 30, 255)
    return Image.fromarray(out), int(unknown.sum())


if __name__ == '__main__':
    src, ch, pi, dst = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    P = palettes()[ch]
    im, bad = colour(Image.open(src), ch, P[pi])
    im.save(dst)
    print(dst, 'unclassified pixels:', bad)
