# Sprite studio

Makes the fighter sprite sheets in `app/assets/fighters/`.

1. `python3 build_bodies.py <makehuman>/makehuman/data out` sculpts the four bodies: MakeHuman's base mesh, skeleton and shape
   targets (CC0, https://github.com/makehumancommunity/makehuman) blended into four builds, bulked up, with each head reshaped to
   its picture and the app's face projected onto the front.
2. `npm i three@0.170.0 playwright` then `node render.js` poses each body for every frame in `SPRITE_ROWS` (from `app/fighter.js`),
   lights it with flat toon shading and an outline shell, and shrinks it to game size by majority vote so the pixels stay crisp.
   `node render.js preview ace idle,cross` writes a quick preview to `out/`.

Change a build in `BUILDS` / `BULK` / `HEAD` (build_bodies.py), a pose in `POSE` (fighter.js), or frame counts in `SPRITE_ROWS`, then run both steps again.
