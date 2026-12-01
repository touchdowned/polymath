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
