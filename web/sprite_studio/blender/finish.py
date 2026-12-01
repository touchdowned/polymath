"""Turn Blender's output for one fighter into game assets.

python3 finish.py <fighter> <folder with <ch>_id.png, <ch>_anchors.json, <ch>_portrait_id.png>
  -> app/assets/fighters/<ch>_sprites.png, _2.png, _3.png   (one sheet per colourway, indexed PNG)
  -> app/assets/fighters/head_<name>.png                     (HUD / select-screen portrait)
  -> app/fighter_anchors.js                                  (where the game's cloth physics hangs belts and scarves)
"""
import sys, os, json, re
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from colour import colour, palettes

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
ASSET = os.path.join(ROOT, 'app', 'assets', 'fighters')
HEADS = {'ace': 'head_boss.png', 'jab': 'head_speed.png', 'tank': 'head_stumper.png', 'coach': 'head_tutor.png'}


def indexed(im):
    """Store as a small palette PNG with index 255 transparent."""
    import numpy as np
    a = np.array(im.getchannel('A'))
    q = im.convert('RGB').quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    idx = np.array(q)
    idx[a == 0] = 255
    out = Image.fromarray(idx.astype(np.uint8), 'P')
    pal = (q.getpalette() or [])[:255 * 3]
    pal += [0] * (255 * 3 - len(pal))
    out.putpalette(pal + [255, 0, 255])
    out.info['transparency'] = 255
    return out


def main(ch, src):
    pals = palettes()[ch]
    idimg = Image.open(os.path.join(src, ch + '_id.png'))
    for k, name in enumerate([ch + '_sprites.png', ch + '_sprites_2.png', ch + '_sprites_3.png']):
        im, bad = colour(idimg, ch, pals[k])
        indexed(im).save(os.path.join(ASSET, name), transparency=255)
        print(name, 'unclassified', bad, os.path.getsize(os.path.join(ASSET, name)) // 1024, 'KB')
    pid = os.path.join(src, ch + '_portrait_id.png')
    if os.path.exists(pid):
        im, _ = colour(Image.open(pid), ch, pals[0])
        im.save(os.path.join(ASSET, HEADS[ch]))
        print(HEADS[ch])
    anc = json.load(open(os.path.join(src, ch + '_anchors.json')))
    p = os.path.join(ROOT, 'app', 'fighter_anchors.js')
    allA = {}
    if os.path.exists(p):
        m = re.search(r'PMFightAnchors=(\{.*\});', open(p).read(), re.S)
        if m:
            allA = json.loads(m.group(1))
    allA[ch] = anc
    open(p, 'w').write('/* made in Blender by web/sprite_studio/blender: for every sprite frame, where the belt ends (waist x, y) and the scarf (neck x, y) attach, in pixels from the feet anchor */\n'
                       '(typeof window!=="undefined"?window:globalThis).PMFightAnchors=' + json.dumps(allA, separators=(',', ':')) + ';\n')
    print('anchors', ch, len(anc), 'rows')
    # frame atlas: every animation's row, frame count, playback speed and anchor (bottom centre between the feet)
    import subprocess
    js = subprocess.run(['node', '-e', "const F=require(%r);console.log(JSON.stringify({rows:F.SPRITE_ROWS,anims:F.SPRITE_ANIMS,fighters:F.ASSETS.fighters}))" % os.path.join(ROOT, 'app', 'fighter.js')],
                        capture_output=True, text=True, check=True).stdout
    G = json.loads(js)
    ap = os.path.join(ASSET, 'atlas.json')
    atlas = json.load(open(ap)) if os.path.exists(ap) else {}
    d = G['fighters'][ch]
    atlas[ch] = dict(sheets=d['sheets'], frameW=d['frameW'], frameH=d['frameH'], anchor=[d['anchorX'], d['anchorY']],
                     animations=[dict(name=r[0], row=i, frames=r[1], fps=r[2] if len(r) > 2 else 0, loop=bool(r[3]) if len(r) > 3 else False)
                                 for i, r in enumerate(G['rows'])])
    json.dump(atlas, open(ap, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
