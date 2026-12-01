# Sprite studio (Blender)

The four fighters are modelled, rigged, posed and rendered in Blender, from scratch, by `blender/fighters.py`.
No outside models or textures are used.

## How a fighter is made

1. **Skeleton**: a 21-bone rig built to heroic proportions (7.5 to 8 heads tall), sized so the leg length
   matches the game's hitboxes.
2. **Body**: muscles (pecs, deltoids, lats, abs, biceps, triceps, quads, hamstrings, calves...) are placed as
   metaball ellipsoids, fused into one surface, voxel-remeshed and smoothed, then skinned to the rig with
   automatic weights.
3. **Clothes**: cut from the body surface (vest, trousers, coat, singlet, wraps, boots), pushed out with fabric
   folds and given thickness, so they bend with the body. Belts, chains, cuffs, studs, laces, collar and
   headband are modelled pieces bound to their bone. The face (eyes, brows, mouth) and hair are modelled too.
4. **Poses**: every sprite cell is posed from the game's own per-frame pose numbers (`blender/cells.json`,
   exported from `app/fighter.js` by `blender/export_cells.js`), so move timing stays tied to the hitboxes.
5. **Render**: toon "ID" shading (which material, and which of four light tones: shadow, mid, key light, rim
   light) plus Freestyle ink lines, at 4x size, then shrunk by majority vote so every pixel is hard-edged.
6. **Colour**: `blender/colour.py` paints the ID image in each of the fighter's three colourways (cool shadows,
   warm lights, ink lines tinted from the colour they sit on), and `blender/finish.py` writes the sheets, the
   portraits, `app/fighter_anchors.js` and `app/assets/fighters/atlas.json`.

## Running it

Blender 5.1+ with the Blender Lab MCP add-on running, and a folder `Documents/polymath-sprites/{in,out}`:

```
node blender/export_cells.js                      # -> blender/cells.json
# copy blender/fighters.py and blender/cells.json to Documents/polymath-sprites/in/
# in Blender: exec(open(r'...\in\fighters.py').read(), g := {}); g['build']('ace'); g['portrait']('ace'); g['sheet_job']('ace')
python3 blender/finish.py ace <folder with ace_id.png, ace_anchors.json, ace_portrait_id.png>
```

Designs (body build, outfit pieces, hair) are the `DESIGN` table at the top of `fighters.py`.

## High-resolution pass (`hires(k, ss)`)

Call `hires(3, 3)` (or higher for close-ups) before `build()` to switch on the detailed parts:

- **Head**: one shared template (`head_shape`), sculpted from a fine sphere. Above the eye line it is a dome; below it the
  head is defined slice by slice (half-width, depth to the face, depth to the back of the skull), with smooth pushes for
  brow, nose, cheekbones, lips and chin, steep-sided cuts for the eye openings and the mouth, and an underside plane that
  gives the jaw a real lower edge over a set-back neck. `HEADS` holds each fighter's variations (jaw, cheekbones, brow
  slant, lids, snarl, hairline). Shaded smooth with edges sharper than 35 degrees kept crisp, plus a Weighted Normal modifier.
- **Eyes and teeth** sit inside the head: eyeballs behind the lids, teeth behind the lips.
- **Hair, brows and beards** (`strands`): Bezier splines with `bevel_depth` and a taper object, pressed flat against the
  head so they overlap in layers, over a scalp layer with a clean hairline. A beard's body is a patch of the face surface
  (`face_patch`) whose edge is slid onto an exact trim line.
- **Hands**: finger and thumb bones; a fused palm and continuous tapered fingers skinned to them. `HANDS` holds the four
  combat poses (fist, open, spear, palm) and `Poser.pose(f, hands=(...))` chooses one per hand.
- **Feet**: heel, outer edge, instep, ball and ankle bones sculpted into the body with an open arch; five separate toes;
  boots get a sole cut to the footprint, a toe box and ankle creases.
- **Light**: the key light is a real sun, so forms cast shadows on each other; hair gets a highlight band.
- `closeup(ch, bone, name, ...)` renders one part in isolation; `build(ch, parts=(...))` builds only what is needed.
