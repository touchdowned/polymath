"""Turn the app's character pictures into small pixel-art heads for the fighter.
Each head is shrunk to the size it is drawn at, cut to a hard edge, reduced to a few colours and given a dark outline,
except where the neck joins, so the body's neck runs straight into the chin. Prints the skin colour to use for each body."""
import os
from PIL import Image
A = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'assets')
OUT = (20, 17, 15, 255)
# source, crop box, output, drawn height in game pixels, neck width, skin colour (None = take it from the chin)
HEADS = [('logo-full.png', (0, 75, 402, 455), 'head_boss.png', 27, 7, (0x8a, 0x5a, 0x24)), ('boss-miss.png', (62, 0, 193, 112), 'head_speed.png', 25, 7, None),
         ('boss-hard.png', (70, 0, 390, 455), 'head_stumper.png', 36, 10, (0xf1, 0xf1, 0xee)), ('coach.png', (95, 0, 305, 255), 'head_tutor.png', 28, 8, None)]
for src, box, out, H, neck, fixed in HEADS:
    im = Image.open(os.path.join(A, src)).convert('RGBA').crop(box); im = im.crop(im.getbbox())
    W = max(8, round(im.width * H / im.height)); im = im.resize((W, H), Image.LANCZOS)
    a = im.getchannel('A').point(lambda v: 255 if v > 110 else 0)
    rgb = im.convert('RGB').quantize(colors=20, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGB')
    core = Image.new('RGBA', (W, H)); core.paste(rgb, (0, 0), a)
    # skin colour: the most common colour in the chin area
    cx = W // 2; px = [core.getpixel((x, y))[:3] for y in range(H - 6, H - 1) for x in range(cx - 3, cx + 4) if core.getpixel((x, y))[3]]
    px = [p for p in px if sum(p) > 120] or px; skin = fixed or max(set(px), key=px.count)
    big = Image.new('RGBA', (W + 2, H + 2)); big.paste(core, (1, 1), core); res = big.copy(); ap = big.getchannel('A').load(); rp = res.load()
    for y in range(H + 2):
        for x in range(W + 2):
            if ap[x, y]: continue
            near = any(0 <= x + dx < W + 2 and 0 <= y + dy < H + 2 and ap[x + dx, y + dy] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if near and not (y >= H and abs(x - (W + 2) // 2) <= neck // 2): rp[x, y] = OUT
    for y in (H - 1, H, H + 1):      # where the neck meets the chin: plain skin, no outline
        for x in range((W + 2) // 2 - neck // 2, (W + 2) // 2 + neck // 2 + 1):
            if y == H + 1 or rp[x, y][3]: rp[x, y] = skin + (255,)
    res.save(os.path.join(A, 'fighters', out), optimize=True)
    print(out, res.size, 'skin #%02x%02x%02x' % skin)
