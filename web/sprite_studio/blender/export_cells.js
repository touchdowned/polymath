/* Exports the game's own per-frame pose numbers (lean, head tilt, arm/leg angles, air height) for every sprite cell, for the Blender rig. */
const F=require('../../../app/fighter.js'),fs=require('fs');
const out={zoom:F.ASSETS.zoom||1,rows:F.SPRITE_ROWS.map(r=>[r[0],r[1]]),chars:{}};
for(const ch of ['ace','jab','coach','tank']){const c=F.CHARS[ch],d=F.ASSETS.fighters[ch],fr=[];
  for(const r of F.SPRITE_ROWS)for(let i=0;i<r[1];i++){const p=F.cellPose(r[0],i,r[1],c),mode=r[0]==='down'?'lie':F.AIR_CELLS[r[0]]||(r[0]==='cmd1'&&c.cmd[1]&&c.cmd[1].air)?'air':'ground';fr.push([+p.lean.toFixed(2),+p.head.toFixed(2),...p.aF.map(v=>+v.toFixed(2)),...p.aB.map(v=>+v.toFixed(2)),...p.lF.map(v=>+v.toFixed(2)),...p.lB.map(v=>+v.toFixed(2)),+(p.dy||0).toFixed(2),+(p.dx||0).toFixed(2),mode==='air'?1:mode==='lie'?2:0])}
  out.chars[ch]={body:c.body,frame:[d.frameW,d.frameH,d.anchorX,d.anchorY],frames:fr}}
fs.writeFileSync(__dirname+'/cells.json',JSON.stringify(out));console.log('cells.json',fs.statSync(__dirname+'/cells.json').size,'bytes');
