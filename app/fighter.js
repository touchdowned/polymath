/* PolyMath Fighter: a 2D arcade fighter on a fixed 60 Hz frame-data loop.
   core (pure simulation, no DOM)  ->  view (canvas, input, sound).  window.PMFight.mount(host, cfg) returns {destroy}.
   One simulation step: inputs -> hitstop/freeze -> fighter state machines -> projectiles -> contact (parry > block > hit) -> push/corner -> gauges/round. */
(function(){
'use strict';
const SRC=(typeof document!=='undefined'&&document.currentScript&&document.currentScript.src)||'',HERE=SRC.replace(/[^\/]*$/,''),VQ=(SRC.match(/\?.*$/)||[''])[0];   // where this file lives, so sprite paths resolve next to it
/* =====================================================================================================
   1. EDIT HERE: SPRITE SHEETS
   -----------------------------------------------------------------------------------------------------
   Each fighter draws from one sprite sheet per colour. Point `sheets` at your own files and set the
   frame size to match. Paths are relative to `base`, which is relative to this file (fighter.js);
   a full URL or a path starting with "/" is used as written.

   Sheet layout: a grid of frames, each frameW x frameH pixels. Every animation is one ROW, frames
   run left to right, and the fighter faces RIGHT (the game flips it when facing left).
   anchorX / anchorY = the pixel inside one frame where the feet touch the floor (usually bottom centre).
   standH = how tall the character stands in the sheet, in pixels. The game scales the sprite so this
   height matches the fighter's hurtbox, which keeps hitboxes lined up with what you see
   (turn on "Hitbox overlay" in Training to check).

   The shipped sheets are modelled, rigged, posed and rendered in Blender by web/sprite_studio/blender/fighters.py
   (bodies sculpted from muscle shapes, clothes and gear modelled on top, toon-shaded with ink lines, shrunk to pixel art).
   assets/fighters/atlas.json lists every animation's row, frame count and speed. Swap in your own files any time.
   A fighter with an empty `sheets` list, or a sheet that fails to load, is drawn with the built-in figure instead. To get a template PNG in exactly this layout, run in the
   browser console on the Games page:   PMFight.downloadSheet('ace', 0)
   ===================================================================================================== */
const ASSETS={
  base:'./assets/fighters/',
  zoom:1.15,     // the shipped sheets are painted this much larger than the hurtboxes, for detail; set to 1 if your art is drawn to standH exactly
  fighters:{
    ace:  {sheets:['ace_sprites.png',  'ace_sprites_2.png',  'ace_sprites_3.png'],  frameW:128,frameH:128,anchorX:64,anchorY:120,standH:76},
    jab:  {sheets:['jab_sprites.png',  'jab_sprites_2.png',  'jab_sprites_3.png'],  frameW:128,frameH:128,anchorX:64,anchorY:120,standH:76},
    tank: {sheets:['tank_sprites.png', 'tank_sprites_2.png', 'tank_sprites_3.png'], frameW:176,frameH:160,anchorX:84,anchorY:152,standH:104.12,
           /* a hand-drawn 2D sheet on a magenta background: keyed and sliced when it loads (see SHEET2D below). `order` names the
              poses as they are found reading the sheet top to bottom, left to right; `tall` = how tall the idle pose stands, in game pixels */
           sheet2d:{src:'stumper_sheet.png',order:['idle','walk','punch','palm','grab','hit'],tall:98}},
    coach:{sheets:['coach_sprites.png','coach_sprites_2.png','coach_sprites_3.png'],frameW:144,frameH:144,anchorX:72,anchorY:136,standH:84.36}
  },
  /* Head pictures (the app's own characters). They are painted onto the built-in figure and baked into the template sheets.
     If you draw your own full sheets you do not need these. */
  heads:{ace:'head_boss.png',jab:'head_speed.png',tank:'head_stumper.png',coach:'head_tutor.png'},
  /* painted portraits for the HUD and the select screen; a fighter without one uses its head picture */
  busts:{tank:'bust_stumper.png'}
};
/* Which row each animation is on, and how many frames it has. Order = row number, top row is 0.
   [name, frames, frames-per-second (0 = not time based), loops]
   Sprites are shown one whole frame at a time, never blended, so movement has the stepped look of arcade animation.
   Raise or lower the frames-per-second numbers to make it snappier or slower.
   Attack rows are split evenly into Startup / Active / Recovery, so 9 frames = 3 + 3 + 3.
   To use different rows or frame counts for one fighter, give that fighter its own `anims` table
   in ASSETS (same format as the one built below). */
const SPRITE_ROWS=[
  ['idle',10,10,1],                                      // breathing in the fighter's own stance
  ['walk',10,0,1],['walkB',10,0,1],                      // full step cycles, forward and backward (frame follows distance walked)
  ['crouching',3,30],['crouch',6,6,1],                   // going down, then breathing while crouched
  ['block',2,20],['cblock',2,20],
  ['prejump',2,20],['air',3,14],['apex',1],['fall',3,10,1],['land',3,20],   // the whole jump: squat, rise, tuck at the top, fall, land
  ['dashF',5,22],['dashB',5,20],
  ['hit',5,16],['hitlo',5,16],['airhit',3,8,1],['down',1],['wake',7,18],
  ['dizzy',10,10,1],['parry',3,20],['parryLo',3,20],['thrown',3,8,1],['win',8,8,1],
  // every normal and command normal has its own row, different for each fighter: startup -> active -> recovery
  ['sLP',10],['sMP',10],['sHP',10],['sLK',10],['sMK',10],['sHK',10],['cLP',10],['cMP',10],['cHP',10],['cLK',10],['cMK',10],['cHK',10],
  ['jLP',10],['jMP',10],['jHP',10],['jLK',10],['jMK',10],['jHK',10],['cmd0',10],['cmd1',10],['cmd2',10],
  // shared rows for the leap attack, throws, specials and Super Arts
  ['cross',10],['roundhouse',10],['jkick',10],['leap',10],['grab',10],['fireball',10],['upper',10],['spin',10],['overhand',10],['shoulder',10],
  // each fighter's own back throw
  ['bthr',10]
];
const SPRITE_ANIMS={};SPRITE_ROWS.forEach((r,i)=>{SPRITE_ANIMS[r[0]]={row:i,frames:r[1],fps:r[2]||0,loop:!!r[3]}});
const SPRITE_COLS=10;

const GUARD_BREAK_STAGGER=48;   // frames a fighter staggers when their guard breaks
/* =====================================================================================================
   2. FEEL: timing knobs (all in frames, 60 per second)
   ===================================================================================================== */
const PARRY_FRAMES=10,AIR_PARRY_FRAMES=7;   // how long a parry tap stays live. These are 3rd Strike's windows; lower them for a stricter game
const EX_COST=40;                       // Super meter an EX special costs (3rd Strike's amount)
const HOLD_MAX=80;                        // frames of holding the button to reach charge level 3
const JUGGLE_MAX=7;                      // how many times a launched fighter can be hit again before they fall free
const JUGGLE_DECAY=.055;                 // each juggle hit pops them up a little lower, so chains get tighter as they go
const KARA_FRAMES=2;                     // how long after a normal starts it can still be kara-cancelled
const BUFFER=5;                         // a button or parry tap pressed up to this many frames early still comes out
const HITSTOP={light:6,medium:9,heavy:12,super:14}; // freeze on impact
const CANCEL_WINDOW=5;                  // frames after the active part in which a connected normal can still be cancelled

const W=384,H=216,GY=178,STAGE=620,FPS=60;
const U=1,D=2,L=4,R=8,LP=16,HP=32,LK=64,HK=128,MP=256,MK=512,BTN=LP|MP|HP|LK|MK|HK,BT={LP,MP,HP,LK,MK,HK};   // six attack buttons: light, medium, heavy punch and kick
const clamp=(x,a,b)=>x<a?a:x>b?b:x,lerp=(a,b,t)=>a+(b-a)*t,sign=x=>x<0?-1:1;

/* ---------- move data: [startup, active, recovery] frames; lvl h=high m=mid l=low o=overhead t=throw ---------- */
const M=(su,ac,re,dmg,stun,lvl,hb,o)=>Object.assign({su,ac,re,dmg,stun,lvl,hb,hs:HITSTOP.medium,hst:16,bst:11,push:3.2,meter:4},o||{});
/* Every fighter has the full six-button set standing, crouching and jumping (18 normals), a leap attack and a throw.
   k = that fighter's scale {r: reach, d: damage, s: speed offset in frames, t: throw range}. A fighter's `over` table changes single moves. */
function normals(k){const Li={hs:HITSTOP.light,hst:13,bst:9},Me={hs:HITSTOP.medium,hst:17,bst:12,push:4},He={hs:HITSTOP.heavy,hst:22,bst:15,push:5},o=(a,b)=>Object.assign({},a,b);return{
  sLP:M(4+k.s,3,6,30*k.d,30,'h',[10,52,26*k.r,10],o(Li,{cancel:1,pose:'jab',chain:1})),
  sMP:M(6+k.s,3,10,65*k.d,60,'h',[10,50,31*k.r,12],o(Me,{cancel:1,pose:'cross'})),
  sHP:M(8+k.s,4,17,95*k.d,90,'h',[10,50,36*k.r,14],o(He,{hst:23,cancel:1,pose:'cross'})),
  sLK:M(5+k.s,3,8,35*k.d,30,'m',[10,24,30*k.r,12],o(Li,{cancel:1,pose:'lowk'})),
  sMK:M(7+k.s,4,13,70*k.d,60,'h',[11,36,37*k.r,13],o(Me,{cancel:1,pose:'roundhouse'})),
  sHK:M(10+k.s,5,19,105*k.d,100,'h',[12,46,42*k.r,14],o(He,{hst:21,push:5.5,cancel:1,pose:'roundhouse'})),
  cLP:M(4+k.s,3,6,25*k.d,25,'m',[10,30,24*k.r,10],o(Li,{cancel:1,pose:'cjab',chain:1,cr:1})),
  cMP:M(6+k.s,3,10,60*k.d,55,'m',[10,30,29*k.r,12],o(Me,{cancel:1,pose:'cjab',cr:1})),
  cHP:M(7+k.s,5,20,90*k.d,90,'h',[6,50,22*k.r,34],o(He,{hst:20,bst:14,push:4,cancel:1,pose:'cupper',cr:1,aa:1})),
  cLK:M(5+k.s,3,8,25*k.d,25,'l',[10,4,30*k.r,10],o(Li,{cancel:1,pose:'clowk',cr:1})),
  cMK:M(7+k.s,3,14,65*k.d,55,'l',[10,4,37*k.r,10],o(Me,{cancel:1,pose:'clowk',cr:1})),
  cHK:M(9+k.s,4,24,90*k.d,80,'l',[10,2,40*k.r,12],o(He,{hst:0,bst:14,push:4,pose:'sweep',cr:1,kd:1})),
  jLP:M(4,8,0,40*k.d,40,'o',[6,22,22*k.r,16],o(Li,{pose:'jpunch',air:1})),
  jMP:M(5,7,0,65*k.d,60,'o',[6,20,25*k.r,18],o(Me,{pose:'jpunch',air:1})),
  jHP:M(6,6,0,85*k.d,80,'o',[6,16,28*k.r,22],o(He,{hst:19,bst:13,pose:'jpunch',air:1})),
  jLK:M(4,10,0,40*k.d,40,'o',[4,10,26*k.r,16],o(Li,{pose:'jkick',air:1})),
  jMK:M(5,8,0,65*k.d,60,'o',[-8,8,40*k.r,16],o(Me,{pose:'jkick',air:1})),            // reaches behind: the cross-up kick
  jHK:M(7,6,0,90*k.d,90,'o',[6,8,34*k.r,20],o(He,{hst:19,bst:13,pose:'jkick',air:1})),
  uoh:M(15,4,12,45*k.d,50,'o',[8,34,26*k.r,26],{hs:HITSTOP.medium,hst:15,bst:8,pose:'leap',hop:1}),
  thr:M(2,2,22,0,0,'t',[6,30,24*k.t,30],{pose:'grab',throwDmg:130*k.d,throwStun:120})}}
const SPEC={
  fireball:(ex)=>M(11,2,ex?26:32,0,0,'m',[0,0,0,0],{pose:'fireball',proj:{vx:ex?4.6:3.4,dmg:60,stun:50,hits:ex?2:1},spec:1,meter:6}),
  upper:(ex)=>M(3,ex?14:10,24,ex?150:120,120,'h',[4,30,22,46],{pose:'upper',rise:ex?7.4:6.4,inv:ex?12:6,kd:1,launch:6.5,spec:1,hits:ex?2:1,hs:HITSTOP.heavy,aa:1,meter:8,push:2}),
  tatsu:(ex)=>M(9,ex?30:20,16,45,45,'h',[4,34,34,22],{pose:'spin',adv:2.6,hits:ex?5:3,hitGap:6,spec:1,kd:ex?1:0,meter:8,hst:18,push:1.5}),
  kicks:(ex)=>M(ex?9:11,6,20,ex?80:70,70,'h',[10,34,36,24],{pose:'roundhouse',adv:5,spec:1,hits:2,hitGap:3,meter:8,hst:22,bst:12,push:2.4,follow:1}),
kfHigh:()=>M(13,4,20,85,90,'o',[8,40,36,32],{pose:'overhand',adv:2,spec:1,meter:5,hst:20,bst:11,push:3,hs:HITSTOP.heavy}),
kfLow:()=>M(8,4,24,75,70,'l',[8,0,42,18],{pose:'cHK',spec:1,meter:5,hst:20,bst:10,push:3,kd:1,cr:1}),
rush:(ex)=>M(ex?9:12,6,18,ex?110:95,90,'h',[10,40,34,18],{pose:'cross',adv:7,armor:ex?1:0,hits:ex?2:1,hitGap:3,spec:1,meter:8,hst:20,bst:13,push:4}),
  headbutt:(ex)=>M(5,10,26,ex?140:115,110,'h',[4,34,22,44],{pose:'upper',rise:5.6,inv:ex?10:4,kd:1,launch:6,spec:1,hs:HITSTOP.heavy,aa:1,meter:8}),
  overhand:(ex)=>M(ex?16:20,4,18,ex?120:100,110,'o',[8,30,30,36],{pose:'overhand',spec:1,hits:ex?2:1,hitGap:3,meter:8,hst:21,bst:10,adv:1.4}),
  cmdgrab:(ex)=>M(5,2,34,0,0,'t',[6,26,ex?52:40,36],{pose:'grab',throwDmg:ex?240:200,throwStun:160,spec:1,meter:10,cmd:1}),
  lariat:(ex)=>M(6,ex?24:16,22,60,60,'h',[-26,40,52,22],{pose:'spin',hits:2,hitGap:8,upInv:ex?24:16,spec:1,kd:1,meter:8,aa:1,hst:20}),
  shoulder:(ex)=>M(12,8,20,ex?120:105,100,'m',[6,26,28,36],{pose:'shoulder',adv:5.2,armor:ex?2:1,spec:1,kd:1,launch:4,meter:8}),
  /* Boss: a long side kick that knocks the opponent away */
  joudan:(ex)=>M(13,4,22,ex?130:115,110,'h',[10,40,40,16],{pose:'roundhouse',spec:1,kd:1,launch:4.2,wall:1,meter:8,push:6,adv:1.2,hs:HITSTOP.heavy}),
  /* Speed: multi-hit rising uppercut and a faster, longer spin kick */
  kupper:(ex)=>M(3,ex?16:12,28,ex?58:68,70,'h',[4,30,22,46],{pose:'upper',rise:ex?7.6:6.8,inv:ex?12:5,kd:1,launch:6.5,spec:1,hits:ex?3:2,hitGap:4,hs:HITSTOP.medium,aa:1,meter:8,push:2}),
  ktatsu:(ex)=>M(7,ex?34:26,16,38,40,'h',[4,34,34,22],{pose:'spin',adv:3.1,hits:ex?6:4,hitGap:6,spec:1,kd:ex?1:0,meter:8,hst:18,push:1.2}),
  /* Stumper: a two-handed clap that is safe on block, and a running grab */
  palm:(ex)=>M(ex?14:17,4,14,ex?70:95,100,'h',[4,28,34,40],{pose:'grab',spec:1,meter:8,hst:24,bst:19,push:6,hits:ex?2:1,hitGap:3,hs:HITSTOP.heavy}),
  rungrab:(ex)=>M(ex?12:16,10,30,0,0,'t',[6,26,30,36],{pose:'grab',adv:5,throwDmg:ex?210:180,throwStun:140,spec:1,meter:10,cmd:1}),
  /* Tutor: a low charging tackle and a leaping knee that must be blocked standing */
  tackle:(ex)=>M(10,8,20,ex?65:100,90,'h',[8,30,34,30],{pose:'shoulder',adv:6,spec:1,hits:ex?2:1,hitGap:4,meter:8,hst:22,bst:12,push:3,launch:ex?6.4:6,kd:1,hitRe:8}),
  knee:(ex)=>M(12,12,10,ex?110:95,90,'o',[4,6,28,32],{pose:'jkick',hop:1,hopV:5.2,hopX:ex?3.1:2.6,spec:1,meter:8,hst:18,bst:12}),
  /* spin kick in the air (Boss and Speed): drifts forward and hits several times */
  airspin:(ex)=>M(6,ex?16:12,0,ex?34:42,40,'h',[-6,10,44,20],{pose:'spin',air:1,hits:ex?3:2,hitGap:5,spec:1,meter:6,hst:16,bst:10,drift:ex?2.4:1.8}),
  /* Stumper: jumps to snatch an opponent out of the air; whiffs completely against anyone on the ground */
  aagrab:(ex)=>M(6,12,24,170,120,'h',[2,40,34,60],{pose:'upper',rise:6.2,spec:1,aaOnly:1,kd:1,launch:2,meter:10,hs:HITSTOP.heavy,push:0}),
  /* Stumper: half-circle grab that hurls the opponent across the stage */
  hurl:(ex)=>M(6,2,36,0,0,'t',[6,26,34,40],{pose:'grab',throwDmg:150,throwStun:90,spec:1,meter:10,cmd:1,hurl:9}),
  /* personal action: leaves you open, but your attacks hit harder for the rest of the round */
  taunt:()=>M(20,1,36,0,0,'h',[0,0,0,0],{pose:'win',taunt:1})};
const SUPER={
  /* a wall that stays on the stage and hits again and again: put it behind or in front of the opponent and attack from the other side */
  aegis:(p)=>M(8,2,18,0,0,'m',[0,0,0,0],{pose:'fireball',proj:{vx:.45,dmg:p.dmg,stun:15,hits:p.hits,aegis:1,life:170,off:48},sup:1,freeze:30}),
  beam:(p)=>M(6,2,46,0,0,'m',[0,0,0,0],{pose:'fireball',proj:{vx:5.2,dmg:p.dmg,stun:p.stun||20,hits:p.hits,big:1},sup:1,freeze:34,hold:p.hold||0}),
  rising:(p)=>M(2,26,34,p.dmg,30,'h',[2,26,26,56],{pose:'upper',rise:8.2,inv:20,hits:p.hits,hitGap:4,kd:1,launch:7.5,sup:1,freeze:34,hs:5,aa:1,push:.6}),
  flurry:(p)=>M(4,34,26,p.dmg,25,'h',[8,30,34,30],{pose:'cross',adv:3.2,inv:8,hits:p.hits,hitGap:Math.floor(30/p.hits),kd:1,launch:4.5,sup:1,freeze:34,hs:4,push:.4}),
  buster:(p)=>M(3,2,40,0,0,'t',[6,26,58,36],{pose:'grab',throwDmg:p.dmg*p.hits,throwStun:200,sup:1,freeze:34,cmd:1})};
/* ---------- poses: joint angles for the built-in figure (also what the template sprite sheets are baked from) ---------- */
const P=(lean,head,aF,aB,lF,lB,dy,dx)=>({lean,head,aF,aB,lF,lB,dy:dy||0,dx:dx||0});
const POSE={
  idle:P(6,0,[35,95],[10,110],[18,-22],[-16,-12],2),idle2:P(8,2,[38,100],[14,112],[20,-26],[-14,-14],4),
  walk1:P(8,0,[30,90],[5,100],[34,-20],[-28,-10],2),walk2:P(8,0,[36,96],[12,106],[-8,-34],[14,-8],3),
  crouch:P(18,-6,[40,110],[20,115],[78,-118],[30,-112],30),cblock:P(10,-8,[70,140],[55,140],[78,-118],[30,-112],30),
  block:P(-4,-6,[62,138],[48,140],[14,-22],[-18,-10],3),
  prejump:P(14,0,[10,40],[-10,40],[50,-80],[20,-80],18),air:P(4,4,[30,70],[-30,60],[52,-88],[10,-70],0),fall:P(2,6,[60,40],[-50,40],[30,-50],[-6,-40],0),
  dashF:P(24,6,[-20,60],[-50,70],[52,-40],[-40,-40],6),dashB:P(-18,-4,[40,60],[20,70],[-20,-10],[30,-50],4),
  jab:P(10,0,[88,4],[10,120],[20,-24],[-16,-12],2),jabW:P(4,0,[50,120],[10,115],[18,-22],[-16,-12],2),
  cross:P(26,4,[30,120],[92,2],[30,-30],[-30,-6],4),crossW:P(-6,-2,[20,110],[-20,120],[16,-20],[-18,-14],2),
  lowk:P(-8,-4,[30,90],[-10,90],[62,-6],[-14,-18],2),roundhouse:P(-22,-8,[10,60],[-40,70],[104,-4],[-10,-20],0),kickW:P(4,0,[30,90],[-10,90],[50,-90],[-12,-16],2),
  cjab:P(20,-4,[84,6],[20,115],[78,-118],[30,-112],30),cupper:P(4,-10,[160,20],[20,110],[50,-70],[10,-60],12),clowk:P(10,-6,[40,110],[20,115],[84,-8],[30,-112],32),sweep:P(-20,-10,[-30,40],[-60,40],[92,-2],[30,-120],36),
  jpunch:P(20,6,[110,10],[-30,70],[50,-90],[10,-70],0),jkick:P(-10,0,[30,60],[-30,60],[78,-6],[10,-100],0),
  leap:P(30,10,[150,20],[-20,60],[40,-70],[-10,-50],-6),grab:P(22,4,[80,20],[70,24],[26,-26],[-24,-8],4),thrown:P(-30,-20,[-60,20],[-80,20],[20,-30],[-10,-20],0),
  fireball:P(24,2,[86,8],[80,10],[36,-34],[-34,-4],8),fireW:P(-10,0,[-30,110],[-40,110],[20,-30],[-22,-10],6),
  upper:P(-6,-12,[176,6],[20,110],[30,-10],[-10,-60],-2),spin:P(0,0,[90,0],[-90,0],[96,-4],[-6,-10],0),overhand:P(34,8,[120,30],[10,100],[30,-36],[-30,-6],6),shoulder:P(40,10,[20,110],[30,120],[40,-40],[-36,-6],8),
  hit:P(-22,-16,[-20,60],[-40,50],[10,-20],[-20,-16],2),hitlo:P(26,14,[40,90],[20,90],[20,-30],[-16,-20],8),
  airhit:P(-50,-20,[-90,20],[-120,20],[60,-30],[20,-20],0),down:P(-90,-10,[-100,10],[-120,10],[86,-6],[80,-4],62),wake:P(30,10,[30,80],[10,80],[80,-110],[40,-110],26),
  dizzy:P(10,20,[10,20],[-10,20],[14,-20],[-14,-14],4),dizzy2:P(-8,-18,[14,24],[-14,24],[12,-18],[-16,-12],4),parry:P(-2,-4,[70,40],[20,100],[26,-28],[-26,-6],3),parryLo:P(16,-6,[50,-10],[20,110],[70,-110],[30,-108],26),
  win:P(-6,-10,[170,10],[20,60],[10,-10],[-10,-6],0),win2:P(-4,-8,[176,-10],[24,64],[8,-8],[-12,-8],1),
  walkP1:P(8,0,[32,92],[8,102],[10,-52],[-4,-4],1),walkP2:P(8,0,[34,94],[10,104],[-2,-6],[8,-48],1),crouch2:P(20,-5,[42,112],[22,117],[80,-121],[32,-115],32),
  apex:P(6,4,[40,80],[-20,70],[72,-112],[30,-100],0),fall2:P(0,6,[72,30],[-62,30],[24,-40],[-10,-30],0),land:P(16,2,[30,60],[-10,60],[60,-90],[24,-80],16)};
/* The roster. Each fighter is one of the app's own characters, with the size, build and move list of a classic archetype:
     ace   Boss     the logo                              the all-rounder: average height, athletic
     jab   Speed    the face you get for wrong answers    the rushdown one: same size, quicker
     coach Tutor    the tutor                             the set-play one: tall and heavily muscled
     tank  Stumper  the hard-question face                the giant grappler: well over a head taller than anyone else
   body: h height, w hurtbox width, chest / arm / leg thickness, head = size of the head picture.
   specs: which special each motion gives.  qcf = down, down-forward, forward.  qcb = down, down-back, back.  dp = forward, down, down-forward.  P punch, K kick.
   cmd:   command normals: hold a direction (f forward, b back, d down in the air) and press one button.
   tcs:   target combos: press the buttons in order while each hit connects.
   over:  changes to single normals for this fighter. */
const CHARS={
  ace:{name:'Boss',poses:{idle:P(5,0,[40,100],[15,115],[24,-30],[-22,-16],3),idle2:P(7,2,[42,104],[18,116],[26,-37],[-20,-21],7)},title:'The Logo',kind:'All-rounder',walk:1.75,back:1.3,jump:6.6,jx:2.1,hp:1000,stunMax:700,k:{r:1,d:1,s:0,t:1},body:{h:1,w:1,chest:1.2,arm:1.15,leg:1.1,head:1},
    specs:{qcfP:'fireball',dpP:'upper',qcbK:'tatsu',qcfK:'joudan'},names:{qcfP:'Paper Plane',dpP:'Highlighter Uppercut',qcbK:'Flashcard Flurry',qcfK:'Ruler Kick'},
    inputs:[['dpP','dp','P'],['qcfP','qcf','P'],['qcbK','qcb','K'],['qcfK','qcf','K']],airSpin:1,
    cmd:[{dir:'f',btn:'MP',name:'Pencil Chop',mv:M(17,6,14,45,50,'o',[8,40,34,26],{hits:2,hitGap:3,pose:'overhand',hst:17,bst:11,push:1.4})},     // overhead, two hits
         {dir:'f',btn:'HP',name:'Gut Check',mv:M(14,6,16,60,70,'h',[8,38,34,18],{hits:2,hitGap:3,pose:'cross',hst:23,bst:19,adv:1.4,push:1.6,hs:HITSTOP.heavy})}],   // two hits, safe on block
    tcs:[['sHP','sHK']],
    sa:[{name:'Thesis Blast',kind:'beam',bar:110,stocks:2,dmg:62,hits:5},{name:'Rising Citation',kind:'rising',bar:150,stocks:1,dmg:62,hits:7},{name:'Shock Lecture',kind:'beam',bar:130,stocks:1,dmg:48,hits:5,stun:110,hold:1}],
    pal:[['#8a5a24','#2f3542','#5d6b3c','#1fb6a6','#1a1a1a'],['#8a5a24','#7a1f3d','#22252e','#ffc800','#1a1a1a'],['#8a5a24','#e9ecef','#1f3a5f','#ff6b35','#1a1a1a']]},
  jab:{name:'Speed',poses:{idle:P(2,0,[28,70],[-8,95],[20,-22],[-18,-10],2),idle2:P(4,2,[32,77],[-4,101],[22,-29],[-16,-15],6)},title:'The Wrong-Answer Face',kind:'Rushdown',walk:2.1,back:1.55,jump:6.5,jx:2.4,hp:980,stunMax:660,k:{r:1,d:.97,s:-1,t:1},body:{h:1,w:1,chest:1.14,arm:1.1,leg:1.08,head:1,sleeve:1},
    specs:{qcfP:'fireball',dpP:'kupper',qcbK:'ktatsu',qcfK:'kicks'},names:{qcfP:'Sticky Note',dpP:'Eureka Uppercut',qcbK:'Caffeine Rush',qcfK:'Double Shift'},
    inputs:[['dpP','dp','P'],['qcfP','qcf','P'],['qcbK','qcb','K'],['qcfK','qcf','K']],airSpin:1,
    cmd:[{dir:'f',btn:'MK',name:'Quick Step',mv:M(11,4,14,60,60,'h',[12,32,40,14],{adv:2.6,pose:'roundhouse',hst:18,bst:13})},           // stepping kick
         {dir:'b',btn:'MK',name:'Heel Note',mv:M(20,4,13,60,60,'o',[8,40,30,28],{pose:'overhand',hst:17,bst:11})},                      // overhead
         {dir:'f',btn:'HK',name:'Axe Kick',mv:M(22,5,16,90,90,'o',[10,38,34,32],{pose:'overhand',hst:20,bst:13,hs:HITSTOP.heavy})}],    // slow, heavy overhead
    tcs:[['sMP','sHP']],
    sa:[{name:'Cram Session',kind:'rising',bar:100,stocks:2,dmg:38,hits:9},{name:'Knockout Thesis',kind:'rising',bar:140,stocks:1,dmg:70,hits:6},{name:'Espresso Shots',kind:'flurry',bar:64,stocks:3,dmg:34,hits:6}],
    pal:[['#98652f','#e8590c','#20232e','#f1f3f5','#1a1a1a'],['#98652f','#1c7ed6','#f1f3f5','#ffd43b','#1a1a1a'],['#98652f','#2b8a3e','#1a1a1a','#f783ac','#1a1a1a']]},
  tank:{name:'Stumper',poses:{idle:P(20,10,[26,30],[10,36],[26,-30],[-22,-12],5),idle2:P(24,13,[30,35],[14,41],[28,-36],[-20,-17],9)},title:'The Hard Question',kind:'Giant grappler',walk:1.15,back:.9,jump:5.7,jx:1.45,hp:1250,stunMax:860,k:{r:1.32,d:1.2,s:2,t:1.5},body:{h:1.37,w:1.6,chest:2.05,arm:2.0,leg:1.85,head:1},
    specs:{qcfP:'shoulder',qcbP:'palm',dpP:'aagrab',qcbK:'cmdgrab',qcfK:'rungrab',hcbK:'hurl'},names:{qcfP:'Backpack Bash',qcbP:'Textbook Clap',dpP:'Pop Quiz Counter',qcbK:'All-Nighter Slam',qcfK:'Hallway Tackle',hcbK:'Detention Toss'},
    /* full circle + punch / kick for the big grabs, half circle back for the clap and the toss, quarter circle + kick for the charge, forward-down-downforward + kick for the anti-air grab */
    inputs:[['qcbK','r360','P'],['qcfK','r360','K'],['qcbP','hcb','P'],['hcbK','hcb','K'],['dpP','dp','K'],['qcfP','qcf','K']],
    cmd:[{dir:'f',btn:'HP',name:'Book Drop',mv:M(19,5,21,125,130,'h',[8,30,54,36],{pose:'overhand',hst:25,bst:16,push:6,hs:HITSTOP.heavy})},    // huge two-handed swing
         {dir:'d',btn:'HP',air:1,name:'Cannonball',mv:M(8,30,0,100,90,'o',[-16,-4,40,22],{pose:'airhit',air:1,hst:20,bst:14,hs:HITSTOP.heavy})}],   // falling body splash
    tcs:[],
    over:{sLP:{chain:0},cLP:{chain:0},sHP:{su:13,re:20,lvl:'o'},sHK:{su:13,re:22},cHK:{su:12,re:26},cHP:{su:9}},
    sa:[{name:'Final Exam Buster',kind:'buster',bar:150,stocks:1,dmg:95,hits:4},{name:'Curve Breaker',kind:'rising',bar:110,stocks:2,dmg:44,hits:5},{name:'Heavy Reading',kind:'flurry',bar:88,stocks:2,dmg:52,hits:5}],
    pal:[['#e3b98f','#1f7a6d','#262b3a','#f2b01e','#1a1a1a'],['#e3b98f','#c92a2a','#1a1a1a','#ffc800','#1a1a1a'],['#e3b98f','#5b3fb5','#f4f4f0','#1a1a1a','#1a1a1a']]},
  coach:{name:'Tutor',poses:{idle:P(-2,0,[62,22],[-18,80],[30,-28],[-30,-10],4),idle2:P(1,2,[66,27],[-14,87],[32,-34],[-28,-15],8)},title:'The Assassin',kind:'Set-play',walk:1.6,back:1.2,jump:6.5,jx:2.0,hp:1050,stunMax:740,k:{r:1.1,d:1.06,s:0,t:1.05},body:{h:1.11,w:1.25,chest:1.65,arm:1.6,leg:1.4,head:1},
    specs:{qcfP:'fireball',dpP:'headbutt',qcfK:'tackle',qcbK:'knee'},names:{qcfP:'Red Pen',dpP:'Head Start',qcfK:'Office Hours Tackle',qcbK:'Deadline Drop'},
    /* charge fighter: hold down then up for the headbutt (punch) and knee drop (kick), hold back then forward + kick for the tackle */
    inputs:[['dpP','cdu','P'],['qcbK','cdu','K'],['qcfK','cbf','K'],['qcfP','qcf','P']],angled:1,
    cmd:[{dir:'f',btn:'MP',name:'Pointer Jab',mv:M(9,4,14,70,70,'h',[10,46,36,14],{adv:2,pose:'cross',cancel:1,hst:18,bst:13})},          // stepping punch
         {dir:'f',btn:'MK',name:'Desk Kick',mv:M(12,4,15,75,70,'h',[12,28,42,14],{adv:2.2,pose:'lowk',hst:18,bst:13})},                   // stepping kick
         {dir:'f',btn:'HP',name:'Gavel',mv:M(19,5,17,95,100,'o',[8,40,34,32],{pose:'overhand',hst:20,bst:13,hs:HITSTOP.heavy})}],         // overhead
    tcs:[['sLP','sMP']],
    over:{cHP:{launch:6.2,kd:1,hst:0}},      // crouching heavy punch launches
    sa:[{name:'Lesson Plan',kind:'flurry',bar:100,stocks:2,dmg:42,hits:8},{name:'Final Grade',kind:'beam',bar:140,stocks:1,dmg:70,hits:5},{name:'Study Wall',kind:'aegis',bar:90,stocks:2,dmg:34,hits:6}],
    pal:[['#82563b','#1c2a4a','#3b3f4a','#4dabf7','#1a1a1a'],['#82563b','#3b1f4a','#1a1a1a','#f06595','#1a1a1a'],['#82563b','#e9ecef','#2b2f3a','#ffc800','#1a1a1a']]}};
/* ---------- every fighter's own attack animations ----------
   Each normal is described by what it is, and the pose is built from that:
     ['p', arm, angle, elbow, lean, opts]   a punch.  arm 'F' = the arm nearer the camera, 'B' = the far arm, '2' = both hands.
                                            angle is measured from straight down (90 = straight ahead, 150 = overhead); elbow 0 = arm locked out.
     ['k', leg, angle, knee, lean, opts]    a kick.   knee 0 = leg locked out, negative = bent.  lean below zero = leaning back.
     opts: step (lunge in), cr (crouching), air (jumping), dy / dx (shift the body), raw (a pose written out in full)
   The wind-up frame is worked out from the strike: punches cock the arm back, kicks chamber the knee. */
const LEGS={st:[[22,-28],[-20,-14]],step:[[38,-32],[-34,-2]],cr:[[78,-118],[30,-112]],air:[[46,-86],[8,-70]]};
function attackPose(d,wind){const kind=d[0],side=d[1],ang=d[2],bend=d[3],lean=d[4]||0,o=d[5]||{};if(o.raw)return wind&&o.rawW?o.rawW:wind?blendPose(JSON.parse(JSON.stringify(o.cr?POSE.crouch:o.air?POSE.fall:POSE.idle)),o.raw,-.25):o.raw;
  const L=o.cr?LEGS.cr:o.air?LEGS.air:o.step&&!wind?LEGS.step:LEGS.st,dy=o.cr?30:o.air?4:(o.dy||0)+(o.step&&!wind?5:2);
  if(kind==='p'){const strike=wind?[-22,118]:[ang,bend],guard=o.cr?[40,112]:o.air?[30,70]:[36,100];
    const aF=side==='B'?(wind?guard:[-8,96]):strike,aB=side==='F'?guard:side==='2'?(wind?[-30,118]:[ang-6,bend+4]):strike;
    return P(wind?lean*.2-4:lean,wind?0:-lean*.3,aF,aB,L[0],L[1],dy,wind?-2:(o.dx||0)+(o.step?4:0))}
  const kick=wind?[Math.min(ang*.75,72),-108]:[ang,bend],sup=o.cr?[26,-108]:o.air?[14,-88]:[-6,-8],arms=o.air?[[40,60],[-30,70]]:[[52,62],[-28,74]],both=side==='2';
  return P(wind?lean*.3:lean,wind?0:-lean*.35,arms[0],arms[1],side==='B'?sup:kick,side==='B'?kick:both?(wind?kick:[ang-10,bend]):(o.cr?[30,-112]:sup),dy,wind?0:(o.dx||0))}
const ATTACKS={
  /* Boss: clean karate. Straight punches from the hip, snap kicks, a rising uppercut. */
  ace:{sLP:['p','F',88,2,4],sMP:['p','B',92,2,14,{step:1}],sHP:['p','B',98,0,24,{step:1,dx:4}],sLK:['k','B',56,-6,-10],sMK:['k','B',84,0,-24],sHK:['k','B',114,0,-26],
    cLP:['p','F',84,2,18,{cr:1}],cMP:['p','B',80,2,26,{cr:1}],cHP:['p','F',168,16,2,{raw:P(4,-10,[166,18],[20,110],[50,-70],[10,-60],12),rawW:P(16,4,[20,120],[30,112],[78,-118],[30,-112],30)}],
    cLK:['k','F',84,-6,-4,{cr:1}],cMK:['k','F',88,0,-10,{cr:1,dx:4}],cHK:['k','F',92,-2,-22,{cr:1,raw:P(-20,-10,[-30,40],[-60,40],[92,-2],[30,-120],36)}],
    jLP:['p','F',112,4,10,{air:1}],jMP:['p','B',104,2,14,{air:1}],jHP:['p','B',128,6,22,{air:1}],jLK:['k','F',62,-80,4,{air:1}],jMK:['k','2',44,-4,-6,{air:1,raw:P(-4,2,[40,60],[-40,60],[52,-6],[-48,-10],2)}],jHK:['k','F',82,0,-12,{air:1}],
    cmd0:['p','B',132,22,26,{step:1}],cmd1:['p','B',72,10,32,{step:1,dx:6}],
    bthr:['p','2',0,0,0,{raw:P(-26,-12,[170,8],[152,18],[30,-44],[-22,-22],8),rawW:P(16,2,[82,10],[70,20],[30,-40],[-24,-14],6)}]},
  /* Speed: loose kickboxing. Hooks with a bent arm, high and spinning kicks, a jumping double hammer. */
  jab:{sLP:['p','F',94,4,8],sMP:['p','B',72,68,18,{step:1}],sHP:['p','B',132,34,20,{step:1}],sLK:['k','B',50,-4,2],sMK:['k','B',90,0,-26],sHK:['k','B',128,0,-36],
    cLP:['p','F',78,4,16,{cr:1}],cMP:['p','B',70,22,30,{cr:1}],cHP:['p','B',142,62,6,{raw:P(8,-8,[30,110],[142,62],[56,-76],[14,-66],14),rawW:P(18,4,[40,112],[-10,120],[78,-118],[30,-112],30)}],
    cLK:['k','B',80,-4,-2,{cr:1}],cMK:['k','F',86,0,-14,{cr:1,dx:5}],cHK:['k','B',96,0,-26,{cr:1}],
    jLP:['p','F',100,4,8,{air:1}],jMP:['p','B',114,8,14,{air:1}],jHP:['p','2',122,10,20,{air:1}],jLK:['k','B',70,-92,6,{air:1}],jMK:['k','2',60,-6,-8,{air:1,raw:P(-8,4,[50,50],[-36,60],[62,-8],[-54,-14],2)}],jHK:['k','B',96,0,-22,{air:1}],
    cmd0:['k','B',86,0,-16,{dx:8}],cmd1:['k','B',150,0,-12],cmd2:['k','B',156,0,-10],
    bthr:['p','2',0,0,0,{raw:P(-58,-8,[122,30],[110,40],[84,-96],[46,-84],38),rawW:P(18,2,[84,12],[72,22],[34,-46],[-20,-16],8)}]},
  /* Tutor: power. Elbows, a long straight, an overhead swing, knees, a two-handed launcher. */
  coach:{sLP:['p','F',80,82,8],sMP:['p','F',90,0,16,{step:1}],sHP:['p','B',142,22,22,{step:1}],sLK:['k','B',46,0,-6],sMK:['k','B',76,-8,-20],sHK:['k','B',100,0,-28],
    cLP:['p','F',70,6,14,{cr:1}],cMP:['p','B',96,2,22,{cr:1}],cHP:['p','2',172,6,0,{raw:P(0,-12,[172,6],[152,20],[40,-60],[6,-50],10),rawW:P(20,6,[10,60],[0,70],[80,-120],[32,-114],32)}],
    cLK:['k','F',82,-4,-2,{cr:1}],cMK:['k','B',86,0,-8,{cr:1}],cHK:['k','F',92,0,-30,{cr:1,dx:6}],
    jLP:['p','F',96,4,8,{air:1}],jMP:['p','F',122,62,14,{air:1}],jHP:['p','B',132,8,22,{air:1}],jLK:['k','F',52,-62,4,{air:1}],jMK:['k','2',72,-100,8,{air:1}],jHK:['k','F',30,0,12,{air:1}],
    cmd0:['p','B',92,0,24,{step:1,dx:6}],cmd1:['k','B',84,0,-14,{dx:6}],cmd2:['p','F',152,10,26,{step:1}],
    bthr:['p','2',0,0,0,{raw:P(-16,-10,[206,4],[36,100],[22,-22],[-28,-12],4),rawW:P(14,2,[86,6],[36,100],[26,-30],[-24,-12],5)}]},
  /* Stumper: a giant. Open-hand slaps, two-handed shoves and hammers, a big boot, a belly flop. */
  tank:{sLP:['p','F',82,10,10],sMP:['p','2',88,4,18,{step:1}],sHP:['p','2',150,10,28,{step:1}],sLK:['k','B',42,0,-4],sMK:['k','B',88,0,-22],sHK:['k','B',104,0,-24],
    cLP:['p','F',62,6,16,{cr:1}],cMP:['p','2',72,6,24,{cr:1}],cHP:['p','2',140,20,6,{raw:P(6,-8,[142,20],[128,26],[52,-74],[12,-62],14),rawW:P(22,6,[30,80],[20,86],[78,-118],[30,-112],30)}],
    cLK:['k','F',80,-4,0,{cr:1}],cMK:['k','B',84,0,-6,{cr:1}],cHK:['k','F',94,0,-26,{cr:1,dx:6}],
    jLP:['p','F',100,6,10,{air:1}],jMP:['p','2',110,8,16,{air:1}],jHP:['p','2',136,10,24,{air:1}],jLK:['k','F',60,-72,6,{air:1}],jMK:['k','2',70,-6,-10,{air:1}],jHK:['k','B',92,-30,-16,{air:1}],
    cmd0:['p','B',122,52,30,{step:1}],cmd1:['p','2',100,10,70,{air:1,raw:P(72,-30,[104,10],[84,12],[-42,-10],[-62,-8],0),rawW:P(30,-10,[60,40],[40,50],[30,-60],[-10,-50],2)}],
    bthr:['p','2',0,0,0,{raw:P(-20,-14,[178,4],[168,8],[34,-46],[-32,-24],10),rawW:P(28,8,[62,20],[52,24],[34,-50],[-26,-20],12)}]}};
const ATTACK_ROWS=['sLP','sMP','sHP','sLK','sMK','sHK','cLP','cMP','cHP','cLK','cMK','cHK','jLP','jMP','jHP','jLK','jMK','jHK','cmd0','cmd1','cmd2','bthr'];
function buildAttacks(ch,c){const T=ATTACKS[ch];if(!T)return;c.poses=c.poses||{};for(const n in T){c.poses[n]=attackPose(T[n],false);c.poses[n+'~w']=attackPose(T[n],true);const m=/^cmd(\d)/.exec(n);if(m){if(c.cmd[+m[1]])c.cmd[+m[1]].mv.pose=n}else if(c.moves[n])c.moves[n].pose=n}}
/* ---------- real frame data ----------
   The numbers below are Street Fighter III: 3rd Strike's own, imported by web/import_framedata.py from the open-source
   Frame Assistant Tool. Each row is [startup, active, recovery, on hit, on block, damage, stun, cancels, chains, knocks down].
   USE_FD3S=false goes back to the hand-tuned numbers. What is applied:
     normals, command normals, the leap attack and throws: startup, active, recovery, hit and block advantage, damage, stun, cancel rules
     specials (light / medium / heavy / EX by the button used) and Super Arts: startup, damage and stun; recovery for grounded ones
     fighters: health, stun gauge, Super meter length and stock count
   Movement (walk speed, jump arcs, how far specials travel) is still this game's own. */
const USE_FD3S=true,DMG_SCALE=1000/160,STUN_SCALE=700/64;
/*FD3S-BEGIN*/
const FD3S={"ace":{"from":"Ryu","n":{"sLP":[5,3,4,4,4,3,3,1,1,0,0],"clLP":[4,3,5,3,3,5,3,1,0,0,0],"sMP":[6,4,9,5,4,17,11,1,0,0,0],"clMP":[6,4,10,2,1,19,7,1,0,0,0],"sHP":[12,3,18,-1,-3,23,13,0,0,0,0],"clHP":[5,4,17,-2,-4,23,15,1,0,0,0],"sLK":[5,4,7,2,2,7,3,0,0,0,0],"sMK":[7,4,15,-4,-5,16,9,0,1,0,0],"clMK":[5,5,11,4,2,19,11,1,0,0,0],"sHK":[9,5,18,-3,-5,24,13,0,0,0,0],"cLP":[5,3,5,3,3,3,3,1,1,0,0],"cMP":[6,4,7,4,3,16,7,1,0,0,0],"cHP":[6,5,19,-6,-8,23,13,1,0,0,0],"cLK":[6,3,7,1,1,3,3,1,1,0,0],"cMK":[8,5,16,-2,-3,14,3,1,0,0,13],"cHK":[8,5,25,null,-13,23,3,0,0,1,13],"jLP":[5,null,null,null,null,8,7,0,0,0,0],"jMP":[5,8,null,null,null,15,13,0,0,0,0],"njMP":[6,5,null,null,null,17,11,0,0,0,0],"jHP":[7,4,null,null,null,24,15,0,0,0,0],"njHP":[7,3,null,null,null,24,15,0,0,0,0],"jLK":[5,10,null,null,null,8,5,0,0,0,0],"njLK":[5,19,null,null,null,8,7,0,0,0,0],"jMK":[6,6,null,null,null,16,9,0,0,0,0],"njMK":[6,6,null,null,null,16,9,0,0,0,0],"jHK":[7,4,null,null,null,21,13,0,0,0,0],"njHK":[7,5,null,null,null,23,13,0,0,0,0],"uoh":[16,9,6,null,null,7,3,0,0,0,0],"thr":[3,1,21,45,0,21,8,0,0,0,0]},"cmd":[[15,12,9,1,-1,15,15,0,0,0,16],[19,6,13,4,2,24,13,0,0,0,0]],"spec":{"qcfP":[[11,null,36,null,-9,10,3,1,0,0,0],[11,null,36,null,-9,10,3,1,0,0,0],[11,null,36,null,-9,10,3,1,0,0,0],[10,null,36,null,0,20,5,1,0,0,0]],"dpP":[[4,11,29,null,-24,24,13,1,0,0,0],[4,14,34,null,-32,27,15,1,0,0,0],[4,18,38,null,-38,30,17,1,0,0,0],[3,19,38,null,-37,32,13,1,0,0,0]],"qcbK":[[11,3,22,null,-12,23,15,0,0,0,0],[12,10,19,null,-8,26,15,0,0,0,0],[12,10,22,null,-11,30,15,0,0,0,0],[11,12,11,null,-4,35,15,0,0,0,0]],"qcfK":[[11,3,28,null,-12,21,17,0,0,0,0],[14,3,27,null,-11,24,17,0,0,0,0],[17,3,26,null,-10,28,17,0,0,0,0],[14,4,27,null,-12,21,7,0,0,0,0]]},"sa":[[4,null,49,null,-12,50,0,0,0,0,0],[1,13,35,null,-25,94,17,0,0,0,0],[4,null,51,null,null,10,17,0,0,0,0]],"stats":{"health":null,"stun":null,"bars":[null,null,null],"move":{"nJ":[4,34,2],"sJ":[6,39,2],"fDash":17,"bDash":16,"wake":[75,48]}}},"jab":{"from":"Ken","n":{"sLP":[6,3,4,4,4,3,3,1,1,0,0],"clLP":[4,3,5,3,3,3,3,1,0,0,0],"sMP":[7,3,10,4,3,16,11,0,0,0,0],"clMP":[5,4,10,2,1,17,7,1,0,0,0],"sHP":[10,3,15,2,0,23,13,0,0,0,0],"clHP":[7,3,15,0,-2,23,15,1,0,0,0],"sLK":[5,4,7,2,2,7,3,0,0,0,0],"sMK":[9,7,16,-2,-6,19,15,0,0,0,6],"sHK":[12,6,19,-2,-4,26,11,0,0,0,6],"cLP":[5,3,5,3,3,3,3,1,1,0,0],"cMP":[6,4,7,4,3,16,7,1,0,0,0],"cHP":[8,5,17,-4,-6,23,13,1,0,0,0],"cLK":[6,3,7,1,1,3,3,1,1,0,0],"cMK":[7,5,17,-3,-4,15,3,1,0,0,13],"cHK":[7,5,26,null,-14,23,3,0,0,1,13],"jLP":[5,null,null,null,null,8,7,0,0,0,0],"njLP":[6,null,null,null,null,10,7,0,0,0,0],"jMP":[6,5,null,null,null,17,11,0,0,0,0],"njMP":[7,5,null,null,null,17,11,0,0,0,0],"jHP":[7,4,null,null,null,23,15,0,0,0,0],"njHP":[8,3,null,null,null,23,15,0,0,0,0],"jLK":[5,10,null,null,null,8,5,0,0,0,0],"njLK":[6,null,null,null,null,8,7,0,0,0,0],"jMK":[6,6,null,null,null,16,9,0,0,0,0],"njMK":[6,6,null,null,null,16,9,0,0,0,0],"jHK":[7,4,null,null,null,22,13,0,0,0,0],"njHK":[8,5,null,null,null,23,13,0,0,0,0],"uoh":[16,8,7,0,-5,7,3,0,0,0,0],"thr":[3,1,21,null,0,21,8,0,0,1,0]},"cmd":[[17,4,15,-1,-4,14,7,0,0,0,0],[19,4,10,2,1,21,13,0,0,0,10],[31,5,18,1,-1,21,11,0,0,0,0]],"spec":{"qcfP":[[12,null,38,null,-11,10,3,1,0,0,0],[12,null,38,null,-11,1,0,1,0,0,0],[12,null,38,null,-11,10,3,1,0,0,0],[12,null,38,null,-6,20,5,1,0,0,0]],"dpP":[[3,8,26,null,-17,26,11,1,0,0,0],[4,14,28,null,-24,28,15,1,0,0,0],[4,21,32,null,-31,32,15,1,0,0,0],[2,20,38,null,-36,34,17,1,0,0,0]],"qcbK":[[7,7,14,null,-5,19,9,1,0,0,0],[7,14,15,null,-6,23,13,1,0,0,0],[7,17,15,null,-7,27,15,1,0,0,0],[5,21,13,null,-3,34,17,1,0,0,0]]},"sa":[[1,34,45,null,-38,69,6,0,0,0,0],[2,36,61,null,-80,67,0,0,0,0,0],[2,9,27,null,-11,51,16,0,0,0,0]],"stats":{"health":1200,"stun":64,"bars":[[2,112],[1,104],[3,80]],"move":{"nJ":[4,34,2],"sJ":[6,39,2],"fDash":17,"bDash":16,"wake":[75,48]}}},"coach":{"from":"Urien","n":{"sLP":[5,2,6,3,3,3,3,1,1,0,0],"sMP":[6,5,10,1,0,14,9,1,0,0,0],"sHP":[11,4,15,-1,-3,23,15,0,0,0,-6],"sLK":[6,2,7,2,2,5,3,1,0,0,0],"sMK":[9,2,15,-3,-4,14,9,0,0,0,0],"sHK":[18,6,20,-5,-7,16,9,0,0,0,-10],"cLP":[5,2,7,1,1,3,3,1,1,0,0],"cMP":[12,4,15,-1,-2,10,3,0,0,0,0],"cHP":[10,2,25,null,-10,18,9,1,0,1,2],"cLK":[6,1,9,1,1,3,3,1,0,0,0],"cMK":[8,3,11,1,0,12,3,0,0,0,0],"cHK":[13,3,21,null,-13,17,3,0,0,1,0],"jLP":[5,null,null,null,null,8,7,0,0,0,0],"jMP":[7,4,null,null,null,16,9,0,0,0,0],"jHP":[8,3,null,null,null,23,11,0,0,0,0],"jLK":[5,10,null,null,null,8,7,0,0,0,0],"jMK":[7,4,null,null,null,16,9,0,0,0,0],"jHK":[11,3,null,null,null,23,11,0,0,0,0],"uoh":[16,10,5,null,null,7,3,0,0,0,0],"thr":[3,1,21,null,0,24,8,0,0,1,0]},"cmd":[[10,2,14,-2,-3,14,9,0,0,0,4],[17,3,12,-1,-2,16,9,0,0,0,0],[15,1,21,-4,-6,21,3,0,0,0,0]],"spec":{"qcfP":[[15,null,39,null,-8,12,3,1,0,0,0],[15,null,35,null,-4,12,3,1,0,0,0],[15,null,28,null,3,12,3,1,0,0,0],[15,null,55,null,-16,27,5,1,0,0,0]],"dpP":[[8,2,19,null,-5,21,13,0,0,0,0],[10,4,18,null,-6,23,15,0,0,0,0],[13,6,19,null,-9,24,17,0,0,0,0],[10,4,15,null,-1,27,21,0,0,0,0]],"qcfK":[[8,10,25,null,-10,21,7,1,0,0,0],[11,12,26,null,-11,24,9,1,0,0,0],[14,15,27,null,-12,26,11,1,0,0,0],[7,34,39,null,-9,29,17,1,0,0,0]],"qcbK":[[25,12,7,null,-16,19,11,0,0,0,0],[25,12,7,null,-16,19,11,0,0,0,0],[25,12,7,null,-16,19,11,0,0,0,0],[27,5,7,null,-14,23,17,0,0,0,0]]},"sa":[[1,55,23,null,-18,69,0,0,0,0,0],[2,75,91,null,-36,48,33,0,0,0,0],[null,null,12,null,65,23,0,0,0,0,0]],"stats":{"health":null,"stun":null,"bars":[null,null,null],"move":{"nJ":[4,34,2],"sJ":[6,39,2],"fDash":17,"bDash":16,"wake":[75,48]}}},"tank":{"from":"Hugo","n":{"sLP":[5,4,8,-1,-1,6,5,0,1,0,0],"sMP":[11,7,12,0,-5,21,13,0,0,0,0],"sHP":[17,7,15,-1,-3,30,21,0,0,0,0],"sLK":[6,4,9,1,1,8,3,1,0,0,0],"sMK":[10,6,23,1,-4,19,13,0,0,0,8],"sHK":[22,8,28,-2,-18,26,19,0,0,0,0],"cLP":[5,3,8,-1,-1,5,3,1,1,0,0],"cMP":[8,5,12,-1,-2,16,3,0,0,0,0],"cHP":[14,10,37,null,-29,19,13,0,0,1,6],"cLK":[4,3,7,2,2,7,3,1,0,0,0],"cMK":[9,5,17,null,-5,17,3,0,0,1,0],"cHK":[12,23,35,null,-43,30,13,0,0,1,0],"jLP":[5,11,null,null,null,7,9,0,0,0,0],"jMP":[8,8,null,null,null,17,13,0,0,0,0],"jHP":[13,5,null,null,null,26,17,0,0,0,0],"jLK":[5,16,null,null,null,10,7,0,0,0,0],"jMK":[7,7,null,null,null,17,11,0,0,0,0],"jHK":[13,7,null,null,null,23,15,0,0,0,0],"uoh":[16,10,5,0,-5,7,3,0,0,0,0],"thr":[3,1,21,null,0,28,12,0,0,1,0]},"cmd":[[15,4,33,4,-14,28,21,0,0,0,0],[10,null,null,null,null,17,17,0,0,0,0]],"spec":{"qcfP":[[12,5,21,null,-8,26,11,0,0,0,0],[16,5,23,null,-10,28,13,0,0,0,0],[25,5,24,null,-11,30,15,0,0,0,0],[7,6,31,null,-22,24,13,0,0,0,0]],"qcbP":[[18,2,9,null,11,19,15,1,0,0,0],[20,2,7,null,16,22,17,1,0,0,0],[23,2,6,null,19,24,19,1,0,0,0],[23,3,10,null,10,36,12,1,0,0,0]],"dpP":[[6,9,30,null,null,32,14,0,0,0,0],[18,10,25,null,null,32,14,0,0,0,0],[13,12,29,null,null,32,14,0,0,0,0],[13,12,29,null,null,32,14,0,0,0,0]],"qcbK":[[3,2,36,null,null,42,18,0,0,0,0],[3,2,36,null,null,45,18,0,0,0,0],[3,2,36,null,null,49,18,0,0,0,0],[3,2,36,null,null,49,18,0,0,0,0]],"qcfK":[[22,2,30,null,null,28,13,0,0,0,0],[32,2,33,null,null,28,13,0,0,0,0],[45,2,36,null,null,28,13,0,0,0,0],[45,2,36,null,null,28,13,0,0,0,0]]},"sa":[[1,2,36,null,null,102,18,0,0,0,0],[5,16,34,null,0,75,27,0,0,0,0],[5,18,47,null,-29,64,24,0,0,0,0]],"stats":{"health":1385,"stun":72,"bars":[[1,128],[2,112],[2,88]],"move":{"nJ":[6,35,3],"sJ":[8,39,3],"fDash":23,"bDash":23,"wake":[69,54]}}}};
/*FD3S-END*/
function applyRow(mv,r,full){if(!r)return mv;const su=r[0],ac=r[1],re=r[2],hits=mv.hits||1;if(su!=null)mv.su=Math.max(1,su-1);
  if(full){if(ac!=null)mv.ac=ac;if(re!=null&&!mv.air)mv.re=re;if(r[3]!=null&&!r[9])mv.hst=Math.max(6,r[3]+mv.ac+mv.re);if(r[4]!=null)mv.bst=Math.max(4,r[4]+mv.ac+mv.re);mv.cancel=r[7];mv.chain=r[8];if(r[9]){mv.kd=1;mv.hst=0}mv.kara=r[10]||0}
  if(r[5]!=null&&mv.lvl!=='t')mv.dmg=Math.round(r[5]*DMG_SCALE/hits);if(r[5]!=null&&mv.lvl==='t')mv.throwDmg=Math.round(r[5]*DMG_SCALE);if(r[6]!=null&&mv.lvl!=='t')mv.stun=Math.round(r[6]*STUN_SCALE/hits);return mv}
function importFrameData(){for(const ch in CHARS){const c=CHARS[ch],d=FD3S[ch];if(!d)continue;
  for(const n in d.n){if(n.slice(0,2)==='cl'){c.moves[n]=applyRow(Object.assign({},c.moves['s'+n.slice(2)]),d.n[n],true)}else if(n.slice(0,2)==='nj'){c.moves[n]=applyRow(Object.assign({},c.moves['j'+n.slice(2)]),d.n[n],true)}else if(c.moves[n])applyRow(c.moves[n],d.n[n],true)}   // cl = the close-range version of a standing normal
  c.cmd.forEach((m,i)=>applyRow(m.mv,d.cmd[i],true));
  const mvs=d.stats.move;if(mvs){const G_=.36;c.preJ=mvs.nJ[0];c.jump=+(G_*(mvs.nJ[1]+1.5)/2).toFixed(3);c.preHJ=mvs.sJ[0];c.hjK=+(mvs.sJ[1]/mvs.nJ[1]).toFixed(3);c.dashF=mvs.fDash;c.dashB=mvs.bDash;c.wake=mvs.wake[0];c.wakeQ=mvs.wake[1]}   // jump squat, time in the air, dash lengths and time on the floor
  if(d.stats.health)c.hp=Math.round(d.stats.health/1200*1000);if(d.stats.stun)c.stunMax=Math.round(d.stats.stun*STUN_SCALE);
  c.sa.forEach((a,i)=>{const b=d.stats.bars[i];if(b){a.stocks=b[0];a.bar=b[1]}const r=d.sa[i];if(r){a.fd=r;if(r[5]!=null)a.dmg=Math.round(r[5]*DMG_SCALE/a.hits)}})}}
for(const c of Object.values(CHARS)){c.moves=normals(c.k);for(const n in (c.over||{}))Object.assign(c.moves[n],c.over[n]);for(const m of c.cmd)c.moves['cmd:'+m.name]=m.mv;c.tc=c.tcs[0]||[]}
for(const ch in CHARS)buildAttacks(ch,CHARS[ch]);
if(USE_FD3S)importFrameData();

/* ---------- fighters ---------- */
function newFighter(id,ch,saI,pal,x,face){const c=CHARS[ch];return{id,ch,c,sa:c.sa[saI],saI,pal,x,y:0,vx:0,vy:0,face,hp:c.hp,red:c.hp,stun:0,stunCool:0,meter:0,st:'idle',f:0,mv:null,hitN:0,lastHit:-99,connected:0,
  hstun:0,bstun:0,pHi:0,pLo:0,pCool:0,pSucc:0,inv:0,upInv:0,armor:0,air:false,jumped:0,airUsed:0,combo:0,comboT:0,scale:0,kd:0,dizzy:0,wins:0,guard:GUARD_MAX,guardCool:0,buff:0,hist:new Array(90).fill(0),raw:0,buf:[],cmd:null,
  tap:{},tapUsed:{},live:0,thrower:null,throwT:0,flash:0,flashC:'',pose:null,walkT:0,highJ:0,short:0,tcI:0,tcC:-1,adv:null,info:null,stats:{parry:0,hits:0}}}
const fwd=f=>f.face>0?R:L,bck=f=>f.face>0?L:R;
/* back throws swap sides; each fighter carries the opponent over in their own way: [how high the arc goes, how many frames it takes] */
const BTHROW={ace:[46,26],jab:[14,22],coach:[30,24],tank:[66,34]};
const bthrMove=c=>Object.assign({},c.moves.thr,{pose:c.poses&&c.poses.bthr?'bthr':'grab',re:c.moves.thr.re+10});
const held=(f,b,ago=0)=>(f.hist[ago]&b)!==0;
const tapped=(f,b)=>f.tap[b]===f.live;
/* a direction tap made up to BUFFER frames early still counts once the fighter is free (buffered parry) */
const tapBuf=(f,b)=>{const t=f.tap[b];if(t==null||f.tapUsed[b]===t||f.live<t||f.live-t>=BUFFER)return false;f.tapUsed[b]=t;return true};
function pressed(f,b,win=BUFFER){let bits=0;const es=[];for(const e of f.buf)if(e.age<=win&&!e.used&&(e.b&b)){bits|=e.b;es.push(e)}if((bits&b)!==b)return null;if(es.length>1&&Math.abs(es[0].age-es[es.length-1].age)>2)return null;return{multi:es}}
function use(e){if(e)for(const x of e.multi)x.used=true}
/* motions are read from history, relative to facing; the newest input is hist[0] */
function motion(f,seq,win){let i=0,need=seq.length-1;for(let a=0;a<win&&need>=0;a++){const h=f.hist[a],dir=(h&U?'u':h&D?'d':'')+((h&fwd(f))?'f':(h&bck(f))?'b':'')||'n';if(dir===seq[need])need--;}return need<0}
const qcf=f=>motion(f,['d','df','f'],14),qcb=f=>motion(f,['d','db','b'],14),dp=f=>motion(f,['f','d','df'],16),qcf2=f=>motion(f,['d','df','f','d','df','f'],30);
/* dash: forward, back to neutral, forward again. Passing through down (a quarter-circle or dragon-punch) is not a dash. */
/* more motions. dirOf: which way the stick points on a past frame, relative to the way the fighter faces */
const dirOf=(f,a)=>{const h=f.hist[a];return((h&U?'u':h&D?'d':'')+((h&fwd(f))?'f':(h&bck(f))?'b':''))||'n'};
const hcb=f=>motion(f,['f','d','b'],20)||motion(f,['f','df','d','db','b'],22),hcf=f=>motion(f,['b','d','f'],20);
/* charge: hold one way for CHARGE frames, then press the other way (a short gap is forgiven) */
const CHARGE=40,QUICK_CHARGE=16,PARTITION=10;   /* charge partitioning: letting go of the charge direction for up to 10 frames (a dash, a normal) does not lose it */
     /* after a tackle lands, the next charge only needs 16 frames: that is what makes tackle chains possible */
function charge(f,hold,rel){let a=0;while(a<8&&dirOf(f,a).indexOf(rel)<0)a++;if(a>=8)return false;while(a<14&&dirOf(f,a).indexOf(hold)<0)a++;if(a>=14)return false;let n=0,gap=0;while(a<90&&gap<=PARTITION){if(dirOf(f,a).indexOf(hold)>=0){n++;gap=0}else gap++;a++}return n>=(f.qc>0?QUICK_CHARGE:CHARGE)}
/* full circle: the stick passed through all four straight directions recently (in any order); two full turns for 720 */
function spinCount(f,win){let last='',n=0;const seen=new Set();for(let a=0;a<win;a++){const d=dirOf(f,a);if(d.length===1&&d!=='n'&&d!==last){last=d;n++;seen.add(d)}}return seen.size>=4?n:0}
const r360=f=>spinCount(f,28)>=4,r720=f=>spinCount(f,60)>=7;
const MOTION={qcf,qcb,dp,hcb,hcf,r360,cbf:f=>charge(f,'b','f'),cdu:f=>charge(f,'d','u')};
function dashTap(f,dirBit){const now=f.hist[0];if(!(now&dirBit)||(f.hist[1]&dirBit)||(now&(U|D)))return false;let gap=false;for(let a=1;a<12;a++){const h=f.hist[a];if(h&(U|D))return false;if(!(h&dirBit))gap=true;else if(gap)return true}return false}

function start(f,st){f.st=st;f.f=0;if(st!=='attack')f.mv=null}
function attack(f,mv,name,label){f.karaDone=f.st==='attack'&&f.f<=KARA_FRAMES?1:0;f.st='attack';f.f=0;f.mv=mv;f.mvName=name;f.mvLabel=label||'';f.hitN=0;f.lastHit=-99;f.connected=0;f.armor=mv.armor||0;f.inv=mv.inv||0;f.upInv=mv.upInv||0;if(mv.rise){f.vy=0}if(mv.hop){f.air=true;f.vy=mv.hopV||3.4;f.vx=f.face*(mv.hopX||1.3)}}
const actionable=f=>f.st==='idle'||f.st==='walk'||f.st==='crouch';
const canBlock=f=>!f.air&&(actionable(f)||f.st==='block');
function spend(f,amt){if(f.meter<amt-.01)return false;f.meter-=amt;return true}
/* Two systems of this game's own, on top of the classic ones:
   Guard gauge: every blocked hit wears it down and it refills when you stop blocking. Empty = GUARD BREAK, a short stagger. Blocking forever is not safe.
   Cram mode: below a quarter health a fighter builds Super meter half again as fast. */
const GUARD_MAX=100,GUARD_BREAK_FRAMES=GUARD_BREAK_STAGGER;
function gain(f,amt){if(f.hp<=f.c.hp*.25)amt*=1.5;f.meter=Math.min(f.sa.bar*f.sa.stocks,f.meter+amt)}

function tryCommands(G,f,fromCancel){const c=f.c,P=pressed(f,HP)||pressed(f,MP)||pressed(f,LP),K=pressed(f,HK)||pressed(f,MK)||pressed(f,LK),PP=pressed(f,LP|MP,4)||pressed(f,MP|HP,4)||pressed(f,LP|HP,4),KK=pressed(f,LK|MK,4)||pressed(f,MK|HK,4)||pressed(f,LK|HK,4);const ai=f.cmd;f.cmd=null;
  const doSpec=(key,ex,e)=>{const nm=c.specs[key];if(!nm)return false;if(ex&&!spend(f,EX_COST))ex=false;const bits=e&&e.multi?e.multi.reduce((a,x)=>a|x.b,0):0,str=ex?3:bits&(HP|HK)?2:bits&(MP|MK)?1:bits?0:ai&&ai.str!=null?ai.str:nm==='aagrab'?0:1;   // which button decides light / medium / heavy
    use(e);const mv0=SPEC[nm](ex),fd=USE_FD3S&&FD3S[f.ch]&&FD3S[f.ch].spec[key];if(fd)applyRow(mv0,fd[str],false);
    {const r=fd&&fd[str];if(r&&r[1]!=null&&r[2]!=null){if(mv0.rise){const land=Math.min(12,r[2]),airT=r[1]+r[2]-land;mv0.ac=r[1];mv0.re=land;mv0.rise=+(.36*(airT+1.5)/2).toFixed(2)}   // rising moves stay in the air for active + recovery, less a short landing
        else if(!mv0.proj&&!mv0.hop&&mv0.lvl!=='t'&&!(mv0.hits>1)&&!mv0.adv){mv0.ac=r[1];mv0.re=r[2]}}}   // single-hit grounded specials take the data's active and recovery; multi-hit and travelling ones keep this game's own
    if(fd&&fd[str]&&fd[str][2]!=null&&mv0.proj)mv0.re=Math.max(8,fd[str][2]-mv0.ac);
    f.str=str;attack(f,mv0,nm+(ex?' EX':''),(c.names&&c.names[key]||nm)+(ex?' EX':''));f.ex=ex;if(ex){f.flash=10;f.flashC='#ffe066'}return true};
  // super: double quarter-circle forward + punch
  if((((f.sa.kind==='buster'?r720(f):qcf2(f))&&(P||K))||(ai&&ai.t==='super'))&&f.meter>=f.sa.bar&&!f.air){if(!fromCancel||(f.mv&&(f.mv.cancel||f.mv.spec)&&!f.mv.sup)){use(P||K);spend(f,f.sa.bar);superArt(G,f);return true}}
  if(f.air){if(c.airSpin&&!f.airUsed&&f.st==='air'&&(qcb(f)&&(K||KK)||(ai&&ai.t==='airspin'))){const ex=!!KK&&spend(f,EX_COST);use(KK||K);attack(f,SPEC.airspin(ex),'airspin'+(ex?' EX':''),'Air '+c.names.qcbK+(ex?' EX':''));f.airUsed=1;f.ex=ex;return true}return false}
  if(fromCancel&&f.mv&&f.mv.spec)return false;
  if(ai&&ai.t==='spec')return doSpec(ai.k,ai.ex,null);
  /* the fighter's command list, most demanding motion first: [slot, motion, P or K] */
  for(const [key,mo,btn] of c.inputs){if(!MOTION[mo](f))continue;const one=btn==='P'?P:K,two=btn==='P'?PP:KK;if(one||two)return doSpec(key,!!two,two||one)}
  return false}
function superArt(G,f){G.flash=7;G.flashC='#ffffff';G.shake=5;const mv=SUPER[f.sa.kind](f.sa);if(USE_FD3S&&f.sa.fd&&f.sa.fd[0]!=null)mv.su=Math.max(1,f.sa.fd[0]-1);attack(f,mv,f.sa.name,f.sa.name);G.freeze=mv.freeze;G.freezeBy=f.id;G.fx.push({t:'super',x:f.x,y:GY-50,f:0});G.snd.push('super')}
function tryNormals(G,f){const c=f.c,cr=held(f,D);let e;
  if((e=pressed(f,LP|LK,3))){use(e);const bk=held(f,bck(f));attack(f,bk?bthrMove(c):c.moves.thr,bk?'Back throw':'Throw');f.thrBack=bk?1:0;return true}   // holding back throws them behind you and swaps sides
  if((e=pressed(f,MP|MK,3))){use(e);attack(f,c.moves.uoh,'Leap attack','Leap attack');return true}
  if((e=pressed(f,HP|HK,3))){use(e);attack(f,SPEC.taunt(),'Taunt','Taunt');return true}
  if(!cr)for(const m of c.cmd){if(m.air)continue;if(held(f,m.dir==='f'?fwd(f):bck(f))&&(e=pressed(f,BT[m.btn]))){use(e);attack(f,m.mv,(m.dir)+m.btn,m.name);f.tcI=0;f.chainN=0;return true}}   // command normals
  for(const n of ['HP','HK','MP','MK','LP','LK']){if((e=pressed(f,BT[n]))){use(e);const o=G.p[1-f.id],near=Math.abs(o.x-f.x)<(f.c.body.w+o.c.body.w)*11+16,far=(cr?'c':'s')+n,nm=!cr&&near&&c.moves['cl'+n]?'cl'+n:far;   // standing normals have a close-range version when the opponent is right there
      attack(f,c.moves[nm],nm);f.tcC=c.tcs.findIndex(t=>t[0]===far);f.tcI=f.tcC>=0?1:0;f.chainN=0;return true}}
  return false}

function stepFighter(G,f,o){const c=f.c;f.f++;f.live++;if(f.guardCool>0)f.guardCool--;else if(f.guard<GUARD_MAX)f.guard=Math.min(GUARD_MAX,f.guard+.6);if(f.pHi>0)f.pHi--;if(f.pLo>0)f.pLo--;if(f.pCool>0)f.pCool--;if(f.qc>0)f.qc--;if(f.thrInv>0)f.thrInv--;if(f.inv>0)f.inv--;if(f.upInv>0)f.upInv--;if(f.flash>0)f.flash--;if(f.pSucc>0)f.pSucc--;
  if(f.comboT>0&&--f.comboT===0){f.combo=0;f.scale=0}
  if(f.stunCool>0)f.stunCool--;else if(f.stun>0&&f.st!=='dizzy')f.stun=Math.max(0,f.stun-1.2);
  if(f.red>f.hp)f.red=Math.max(f.hp,f.red-3);
  const F=fwd(f),B=bck(f);
  // parry taps: a fresh press opens the window; a lockout stops mashing
  if(f.pCool===0&&(f.st==='idle'||f.st==='walk'||f.st==='crouch'||f.st==='air'||f.st==='prejump')){if(tapBuf(f,F)){f.pHi=f.air?AIR_PARRY_FRAMES:PARRY_FRAMES;f.pCool=23}else if(!f.air&&tapBuf(f,D)){f.pLo=PARRY_FRAMES;f.pCool=23}}
  if(f.st==='block'&&f.rpCool===0){if(tapped(f,F)){f.pHi=3;f.rp=1;f.rpCool=16}else if(tapped(f,D)){f.pLo=3;f.rp=1;f.rpCool=16}}if(f.rpCool>0)f.rpCool--;
  // face the opponent whenever free to
  if(actionable(f)&&!f.air)f.face=o.x>=f.x?1:-1;
  switch(f.st){
  case'idle':case'walk':case'crouch':{f.vx=0;
    if(tryCommands(G,f)||tryNormals(G,f))break;
    if(dashTap(f,F)){start(f,'dashF');break}if(dashTap(f,B)){start(f,'dashB');f.inv=7;break}
    if(held(f,U)){f.highJ=0;for(let a=1;a<9;a++)if(f.hist[a]&D){f.highJ=1;break}f.jdir=held(f,F)?1:held(f,B)?-1:0;start(f,'prejump');break}
    if(held(f,D)){if(f.st!=='crouch')start(f,'crouch');break}
    if(held(f,F)){if(f.st!=='walk')start(f,'walk');f.x+=f.face*c.walk;f.walkT+=c.walk;f.wd=1;break}
    if(held(f,B)){if(f.st!=='walk')start(f,'walk');f.x-=f.face*c.back;f.walkT+=c.back;f.wd=-1;break}
    if(f.st!=='idle')start(f,'idle');break}
  case'prejump':{if(tryCommands(G,f))break;if(!held(f,U))f.short=1;if(f.f>=(f.highJ?c.preHJ||4:c.preJ||4)){const v=c.jump*(f.highJ?c.hjK||1.22:f.short&&!f.highJ?.74:1);f.vy=v;f.vx=f.jdir*f.face*c.jx*(f.highJ?1.15:1);f.air=true;f.airUsed=0;f.short=0;start(f,'air')}break}
  case'air':{if(tryCommands(G,f))break;if(!f.airUsed){let e,did=0;for(const m of c.cmd)if(m.air&&held(f,D)&&(e=pressed(f,BT[m.btn]))){use(e);attack(f,m.mv,'j'+m.dir+m.btn,m.name);f.airUsed=1;did=1;break}
      if(!did)for(const n of ['HP','HK','MP','MK','LP','LK'])if((e=pressed(f,BT[n]))){use(e);const nm=f.jdir===0&&c.moves['nj'+n]?'nj'+n:'j'+n;attack(f,c.moves[nm],nm);f.airUsed=1;break}}break}
  case'dashF':{const n=c.dashF||15;f.x+=f.face*(f.f<n*.72?4.4*15/n:1.2);if(f.f>=n)start(f,'idle');break}
  case'dashB':{const n=c.dashB||19;if(f.f<n*.32){f.x-=f.face*4.6}else if(f.f<n*.74)f.x-=f.face*1.6;if(f.f>=n)start(f,'idle');break}
  case'attack':{const mv=f.mv;
    /* hold-to-charge Super: keep a punch held at the end of the wind-up to charge through levels 1 to 3; level 3 cannot be blocked */
    if(mv.hold&&f.f===mv.su&&(held(f,LP)||held(f,MP)||held(f,HP))&&(f.chg||0)<HOLD_MAX){f.chg=(f.chg||0)+1;f.f--;if(f.chg===HOLD_MAX/2||f.chg===HOLD_MAX){f.flash=10;f.flashC='#9fd8ff';G.snd.push('parry');G.msg={t:'CHARGE LEVEL '+(f.chg===HOLD_MAX?3:2),f:0,id:f.id}}break}
    const t=f.f,act=t>mv.su&&t<=mv.su+mv.ac;
    if(mv.follow&&f.connected&&t>mv.su+2&&t<=mv.su+mv.ac+14){const e=pressed(f,LK,3)||pressed(f,MK,3)||pressed(f,HK,3);if(e){use(e);const lo=held(f,D);attack(f,SPEC[lo?'kfLow':'kfHigh'](),lo?'kfLow':'kfHigh',lo?'Low Finish':'High Finish');break}}   // Speed's kick special branches: kick for an overhead, down + kick for a sweep
    /* kara cancel: in the first two frames a normal can still be swapped for a throw, special or Super, and the new move keeps the normal's forward step */
    if(t<=KARA_FRAMES&&!mv.spec&&!mv.sup&&mv.lvl!=='t'&&!mv.air&&!f.karaDone){const e=pressed(f,LP|LK,3);let did=false;if(e){use(e);const bk=held(f,bck(f));attack(f,bk?bthrMove(c):c.moves.thr,bk?'Back throw':'Throw');f.thrBack=bk?1:0;did=true}else if(tryCommands(G,f))did=true;if(did){f.x+=f.face*(mv.kara||0)*.76;f.karaDone=1;break}}
    if(mv.adv&&act)f.x+=f.face*mv.adv;if(mv.drift&&f.air)f.vx=f.face*mv.drift;if(mv.taunt&&t===mv.su+1){f.buff=Math.min(2,(f.buff||0)+1);G.msg={t:'FIRED UP',f:0,id:f.id};f.flash=10;f.flashC='#ffb347'}if(mv.rise&&t===mv.su+1){f.air=true;f.vy=mv.rise;f.vx=f.face*1.1}
    if(mv.proj&&t===mv.su+1){const lv=mv.hold?1+Math.floor((f.chg||0)/(HOLD_MAX/2)):1;f.chg=0;G.proj.push({unb:lv>=3?1:0,lvl:lv,kind:f.ch,ex:f.ex?1:0,own:f.id,x:f.x+f.face*(mv.proj.off||22),y:46,vy:(f.c.angled&&!mv.sup?[0,.9,1.9,.5][f.str||0]:0),vx:f.face*mv.proj.vx*(f.c.angled&&!mv.sup?[1,.92,.75,1.1][f.str||0]:1),dmg:mv.proj.dmg,stun:mv.proj.stun*[1,1,1.6,2.4][lv],hits:mv.proj.hits+lv-1,big:mv.proj.big||0,aegis:mv.proj.aegis||0,life:mv.proj.life||0,f:0,cool:0,sup:mv.sup||0});G.snd.push('whoosh')}
    // cancels: only after the move has touched the opponent, and only early
    if(f.connected&&t<=mv.su+mv.ac+CANCEL_WINDOW){if((mv.cancel||mv.spec)&&tryCommands(G,f,true))break;
      const tc=c.tcs[f.tcC]||[];if(f.tcI>0&&f.tcI<tc.length){const nb=BT[tc[f.tcI].slice(1)],e=pressed(f,nb);if(e){use(e);const i=f.tcI;attack(f,Object.assign({},c.moves[tc[i]],{su:Math.max(3,Math.min(5,c.moves[tc[i]].su-2)),cancel:1}),'Target combo');f.tcI=i+1;break}}
      if(mv.chain){const e=pressed(f,LP);if(e&&f.chainN<2){use(e);const n=f.chainN+1,nm=f.mvName;attack(f,mv,nm);f.chainN=n;break}}}
    if(mv.air||mv.hop||mv.rise){if(!f.air&&t>mv.su){f.vx=0;if(mv.rise){if(t>mv.su+mv.ac+mv.re-12){start(f,'idle')}}else{f.land=mv.hop?mv.re:4;start(f,'land')}}}
    else if(t>mv.su+mv.ac+mv.re){f.chainN=0;start(f,held(f,D)?'crouch':'idle')}
    break}
  case'land':{f.vx=0;if(f.f>=f.land)start(f,'idle');break}
  case'hit':{if(--f.hstun<=0&&!f.air)start(f,'idle');break}
  case'block':{if(--f.bstun<=0){f.rp=0;start(f,held(f,D)?'crouch':'idle')}break}
  case'airhit':break;
  case'thrown':{f.inv=2;if(f.thrSwap){const th=f.thrower,B=BTHROW[th.ch]||[30,26],u=clamp(1-f.throwT/f.thrLen,0,1);f.x=clamp(th.x+th.face*20*Math.cos(u*Math.PI),12,STAGE-12);f.y=Math.sin(u*Math.PI)*B[0]}if(--f.throwT<=0){const th=f.thrower,tm=th.mv||f.c.moves.thr;hurt(G,th,f,f.thrDmg,f.thrStun,true);const sw=f.thrSwap;if(sw){f.thrSwap=0;f.x=clamp(th.x-th.face*18,12,STAGE-12);f.y=0;f.face=th.face;th.face=-th.face}f.air=true;f.vy=sw&&th.ch==='tank'?2.2:f.thrHurl?5.6:4.6;f.vx=-f.face*(f.thrHurl||2.6);f.kdNext=1;start(f,'airhit');G.shake=8;G.hitstop=HITSTOP.heavy;G.snd.push('heavy')}break}
  case'down':{f.inv=2;if(f.f<12&&tapped(f,D))f.quick=1;const quick=f.quick?(c.wakeQ||38)-16:(c.wake||60)-16;   // tap down as you land to get up sooner
    if(f.f===1&&f.stun>=c.stunMax){f.dizzyNext=1}if(f.f>=quick){start(f,'wake')}break}
  case'wake':{f.inv=2;if(f.f>=16){if(f.dizzyNext){f.dizzyNext=0;f.dizzy=150;f.stun=0;start(f,'dizzy');G.snd.push('dizzy')}else{start(f,'idle');f.thrInv=6}}break}
  case'dizzy':{if(f.buf.some(e=>e.age===0))f.dizzy-=7;if(tapped(f,L)||tapped(f,R))f.dizzy-=4;if(--f.dizzy<=0)start(f,'idle');break}
  case'freeze':{f.vx=0;if(f.f>=(f.breakT||GUARD_BREAK_STAGGER)){f.breakT=0;start(f,'idle')}break}   // guard broken: staggered and open
  case'parry':{if(f.f>=1)start(f,f.air?'air':'idle');break}
  case'ko':break}
  // gravity
  if(f.air){f.vy-=.36;f.y+=f.vy;f.x+=f.vx;if(f.wallB&&f.st==='airhit'&&(f.x<=16||f.x>=STAGE-16)){f.wallB=0;f.vx=-f.vx*.38;f.vy=4.8;f.y=Math.max(f.y,18);G.shake=Math.max(G.shake,6);G.hitstop=Math.max(G.hitstop,6);G.snd.push('thud');G.msg={t:'WALL BOUNCE',f:0,id:1-f.id}}if(f.y<=0&&f.vy<0){f.y=0;f.air=false;f.vy=0;
      if(f.st==='airhit'){f.jug=0;f.wallB=0;if(f.kdNext||f.hp<=0){f.kdNext=0;f.quick=held(f,D)?1:0;start(f,f.hp<=0?'ko':'down');G.shake=Math.max(G.shake,4);G.snd.push('thud')}else{f.land=6;start(f,'land')}}
      else if(f.st==='air'){f.land=3;f.vx=0;start(f,'land')}
      else if(f.st==='hit'){f.vx=0}}}
  else if(f.st==='hit'||f.st==='block'){f.x+=f.vx;f.vx*=.82}}

function hurtbox(f){const b=f.c.body,w=22*b.w,cr=(f.st==='crouch'||(f.st==='attack'&&f.mv.cr)||(f.st==='block'&&f.crB));const h=(cr?46:f.st==='down'?16:f.air?58:76)*b.h;return[f.x-w/2,f.y,w,h]}
function hitbox(f){const mv=f.mv,hb=mv.hb,s=f.c.body.h;const x=f.face>0?f.x+hb[0]:f.x-hb[0]-hb[2];return[x,f.y+hb[1]*s,hb[2],hb[3]*s]}   // heights follow the fighter's size, so a giant's punches come from higher up
const overlap=(a,b)=>a[0]<b[0]+b[2]&&a[0]+a[2]>b[0]&&a[1]<b[1]+b[3]&&a[1]+a[3]>b[1];

function hurt(G,a,d,dmg,stun,raw){if(d.comboEnd){d.combo=0;d.scale=0;d.comboEnd=0}const sc=raw?1:Math.max(.3,1-.1*Math.max(0,d.scale-1));const dm=Math.round(dmg*sc*(1+.12*(a.buff||0)));d.hp=Math.max(0,d.hp-dm);d.stun=Math.min(d.c.stunMax,d.stun+stun*sc);d.stunCool=40;d.cdmg=(d.combo?d.cdmg||0:0)+dm;d.combo++;d.scale++;d.comboT=999;a.stats.hits++;G.lastDmg=dm;return dm}
/* one strike touching one defender: parry beats block beats hit */
function resolve(G,a,d,src){const mv=src.mv,lvl=mv.lvl,air=d.air;if(mv.aaOnly&&!air)return;const px=clamp((a.x+d.x)/2+(src.x!=null?(src.x-(a.x+d.x)/2)*.6:0),d.x-14,d.x+14),py=GY-d.y-(mv.hb?mv.hb[1]+mv.hb[3]/2:44);
  const free=actionable(d)||d.st==='air'||d.st==='prejump'||(d.st==='block'&&d.rp);
  const hiOK=d.pHi>0&&lvl!=='l',loOK=d.pLo>0&&lvl==='l';
  if(free&&(hiOK||loOK)&&(!air||d.pHi>0)){const red=d.st==='block';d.pHi=0;d.pLo=0;d.pCool=0;d.rp=0;d.bstun=0;d.stats.parry++;d.pSucc=20;d.parLo=lvl==='l';gain(d,9);start(d,'parry');d.vx=0;
    G.hitstop=16;G.atkFreeze=a.id;G.flash=6;G.flashC=red?'#ff5a5a':'#bfe4ff';G.fx.push({t:red?'rparry':'parry',x:px,y:py,f:0});G.snd.push('parry');G.msg={t:red?'RED PARRY':'PARRY',f:0,id:d.id};a.advT={hit:'parried'};return'parry'}
  if(lvl!=='t'&&canBlock(d)&&held(d,bck(d))){const cr=held(d,D);if(!((lvl==='l'&&!cr)||(lvl==='o'&&cr))){d.crB=cr;d.bstun=mv.bst;start(d,'block');d.vx=-d.face*mv.push*.9;d.guard=(d.guard==null?GUARD_MAX:d.guard)-(6+src.dmg*.11);d.guardCool=90;
    if(d.guard<=0){d.guard=GUARD_MAX;start(d,'freeze');d.breakT=GUARD_BREAK_FRAMES;G.msg={t:'GUARD BREAK',f:0,id:d.id};G.fx.push({t:'heavy',x:px,y:py,f:0});G.shake=7;G.hitstop=HITSTOP.heavy;G.snd.push('dizzy');gain(a,mv.meter*.5);return}const chip=mv.spec||mv.sup||src.proj?Math.max(1,Math.round(src.dmg*.12)):0;d.hp=Math.max(1,d.hp-chip);gain(a,mv.meter*.5);gain(d,2);
      G.hitstop=Math.max(G.hitstop,Math.round(mv.hs*.7));G.fx.push({t:'block',x:px,y:py,f:0});G.snd.push('block');a.advT={hit:'block',stun:mv.bst};return'block'}}
  if(d.armor>0&&!mv.sup){d.armor--;d.hp=Math.max(1,d.hp-Math.round(src.dmg*.5));d.flash=8;d.flashC='#ffffff';G.hitstop=Math.max(G.hitstop,mv.hs);G.fx.push({t:'block',x:px,y:py,f:0});G.snd.push('block');return'armor'}
  hurt(G,a,d,src.dmg,src.stun);if(G.firstR!==G.round){G.firstR=G.round;G.msg={t:'FIRST ATTACK',f:0,id:a.id}}gain(a,mv.meter);gain(d,3);d.face=a.x<=d.x?-1:1;if(d.st==='attack'&&d.f<=d.mv.su+d.mv.ac)G.msg={t:'COUNTER',f:0,id:a.id};
  const heavy=src.dmg>=85||mv.sup;G.hitstop=Math.max(G.hitstop,mv.hs);G.shake=Math.max(G.shake,heavy?7:3);G.fx.push({t:heavy?'heavy':'hit',x:px,y:py,f:0});G.snd.push(heavy?'heavy':'hit');d.flash=5;d.flashC='#ffffff';
  if(mv.hitRe!=null&&!src.proj){mv.re=mv.hitRe;a.qc=50}
  const last=src.last!==false,jg=d.st==='airhit'?(d.jug||0)+(src.free?0:1):0;d.jug=jg;if(jg>=2)G.msg={t:'JUGGLE ×'+jg,f:0,id:a.id};
  if(d.hp<=0){d.air=true;d.vy=5.2;d.vx=-d.face*2.8;d.kdNext=1;start(d,'airhit');G.slow=50}
  else if(air||(mv.launch&&last)||(mv.kd&&last&&!mv.launch&&false)){d.air=true;d.vy=Math.max(2.4,Math.max(3.4,mv.launch||3.8)*(1-JUGGLE_DECAY*jg));d.vx=-d.face*(mv.launch?1.2:2.2);d.y=Math.max(d.y,1);d.kdNext=(mv.kd||d.stun>=d.c.stunMax)?1:0;start(d,'airhit');if(mv.wall&&!src.proj&&(a.ex||a.str>=2)&&!jg){d.vx=-d.face*5.2;d.vy=3.6;d.wallB=1}}
  else if((mv.kd&&last)||d.stun>=d.c.stunMax){d.air=true;d.vy=3.2;d.vx=-d.face*2.4;d.kdNext=1;start(d,'airhit')}
  else{d.hstun=mv.hst;d.crB=d.st==='crouch';start(d,'hit');d.vx=-d.face*mv.push}
  a.advT={hit:'hit',stun:mv.hst};return'hit'}

function contact(G){const [p,q]=G.p;
  // throws first: both grabbing at once is a tech
  for(const [a,d] of [[p,q],[q,p]]){if(a.st!=='attack'||a.mv.lvl!=='t')continue;const t=a.f;if(t<=a.mv.su||t>a.mv.su+a.mv.ac||a.hitN)continue;
    if(d.air||d.inv>0||d.thrInv>0||d.st==='down'||d.st==='wake'||d.st==='thrown'||d.st==='hit'||d.st==='block'||d.st==='airhit'||d.st==='prejump')continue;if(!overlap(hitbox(a),hurtbox(d)))continue;
    a.hitN=1;if(d.st==='attack'&&d.mv.lvl==='t'&&!d.mv.cmd&&!a.mv.cmd){tech(G,a,d);return}
    d.thrower=a;d.thrHurl=a.mv.hurl||0;d.thrDmg=a.mv.throwDmg;d.thrStun=a.mv.throwStun;d.thrSwap=!a.mv.cmd&&!a.mv.sup&&a.thrBack?1:0;d.throwT=a.mv.sup?40:d.thrSwap?(BTHROW[a.ch]||[30,26])[1]:18;d.thrLen=d.throwT;d.face=-a.face;d.x=a.x+a.face*20;start(d,'thrown');d.techWin=a.mv.cmd?0:7;a.connected=1;G.snd.push('grab');if(a.mv.sup){G.shake=6}}
  for(const d of G.p)if(d.st==='thrown'&&d.techWin>0){d.techWin--;if(pressed(d,LP|LK,3)){tech(G,d.thrower,d);return}}
  // strikes
  for(const [a,d] of [[p,q],[q,p]]){if(a.st!=='attack')continue;const mv=a.mv;if(mv.lvl==='t'||mv.proj)continue;const t=a.f;if(t<=mv.su||t>mv.su+mv.ac)continue;
    const hits=mv.hits||1;if(a.hitN>=hits||t-a.lastHit<(mv.hitGap||99)&&a.hitN>0)continue;if(d.inv>0||d.st==='thrown'||d.st==='ko'||(d.st==='down')||(d.upInv>0&&mv.hb[1]>20)||(d.st==='airhit'&&(d.jug||0)>=JUGGLE_MAX))continue;
    if(!overlap(hitbox(a),hurtbox(d)))continue;a.hitN++;a.lastHit=t;a.connected=1;
    const r=resolve(G,a,d,{mv,dmg:mv.dmg,stun:mv.stun,last:a.hitN>=hits});if(r==='parry'&&hits>1){a.hitN=Math.min(hits,a.hitN)}}
  // projectiles
  for(const pr of G.proj){pr.f++;if(pr.life&&pr.f>pr.life){pr.dead=1;continue}if(pr.cool>0){pr.cool--;continue}const a=G.p[pr.own],d=G.p[1-pr.own];if(d.inv>0||d.st==='thrown'||d.st==='ko'||d.st==='down'||(d.st==='airhit'&&(d.jug||0)>=JUGGLE_MAX&&!pr.aegis))continue;const r=pr.big?16:9;
    if(overlap(pr.aegis?[pr.x-9,2,18,84]:[pr.x-r,pr.y-r,r*2,r*2],hurtbox(d))){pr.hits--;pr.cool=pr.aegis?13:pr.sup?5:8;const mv=M(0,0,0,pr.dmg,pr.stun,pr.unb?'t':'m',[0,36,0,10],{spec:1,sup:pr.sup,hs:pr.sup?5:8,hst:18,bst:12,push:pr.sup?1.2:3.4,meter:pr.sup?0:3,kd:pr.sup&&pr.hits<=0?1:0,launch:pr.aegis?4.6:pr.sup&&pr.hits<=0?5:0});
      const rr=resolve(G,a,d,{mv,dmg:pr.dmg,stun:pr.stun,proj:1,x:pr.x,last:pr.aegis||pr.hits<=0,free:pr.aegis});if(rr==='parry')G.atkFreeze=-1;if(pr.aegis&&rr==='hit'&&d.st==='airhit')d.vx=clamp((pr.x-d.x)*.05,-1,1)+pr.vx;if(pr.hits<=0)pr.dead=1}}
  // two projectiles cancel
  for(let i=0;i<G.proj.length;i++)for(let j=i+1;j<G.proj.length;j++){const a=G.proj[i],b=G.proj[j];if(a.own!==b.own&&Math.abs(a.x-b.x)<14&&!a.dead&&!b.dead&&(a.aegis!==b.aegis)){const w=a.aegis?a:b,o=a.aegis?b:a;o.own=w.own;o.vx=-o.vx;o.cool=4;o.kind=G.p[w.own].ch;G.fx.push({t:'parry',x:o.x,y:GY-o.y,f:0});G.snd.push('parry');G.msg={t:'REFLECTED',f:0,id:w.own}}   // the barrier sends shots back
    else if(a.own!==b.own&&Math.abs(a.x-b.x)<14&&!a.dead&&!b.dead&&(a.aegis||b.aegis||Math.abs(a.y-b.y)<30)){a.hits--;b.hits--;if(a.hits<=0)a.dead=1;if(b.hits<=0)b.dead=1;G.fx.push({t:'block',x:(a.x+b.x)/2,y:GY-a.y,f:0})}}
  G.proj=G.proj.filter(pr=>!pr.dead&&pr.x>-40&&pr.x<STAGE+40)}
function tech(G,a,d){for(const f of [a,d]){start(f,'hit');f.hstun=14;f.vx=-f.face*4.5}G.fx.push({t:'block',x:(a.x+d.x)/2,y:GY-46,f:0});G.msg={t:'TECH BONUS',f:0,id:d.id};G.snd.push('block');G.hitstop=HITSTOP.heavy}

function push(G){const [p,q]=G.p;
  for(const pr of G.proj){pr.x+=pr.vx;if(pr.vy){pr.y+=pr.vy;if(pr.y>230)pr.dead=1}}
  // bodies don't pass through each other on the ground
  const wP=11*p.c.body.w,wQ=11*q.c.body.w;if(Math.abs(p.y-q.y)<50&&p.st!=='thrown'&&q.st!=='thrown'){const dx=q.x-p.x,min=wP+wQ;if(Math.abs(dx)<min){const s=(min-Math.abs(dx))/2*(dx>=0?1:-1);p.x-=s;q.x+=s}}
  // corner: pushback that the wall absorbs goes back into the attacker
  for(const [f,o] of [[p,q],[q,p]]){const lo=14,hi=STAGE-14;if(f.x<lo){const ov=lo-f.x;f.x=lo;if(f.st==='hit'||f.st==='block')o.x+=ov}else if(f.x>hi){const ov=f.x-hi;f.x=hi;if(f.st==='hit'||f.st==='block')o.x-=ov}}
  for(const f of G.p)f.x=clamp(f.x,14,STAGE-14);
  // keep both on screen
  const d=Math.abs(p.x-q.x);if(d>W-40){const m=(p.x+q.x)/2;p.x=m+sign(p.x-m)*(W-40)/2;q.x=m+sign(q.x-m)*(W-40)/2}
  G.cam=clamp(lerp(G.cam,(p.x+q.x)/2-W/2,.2),0,STAGE-W)}

function newGame(cfg){const G={cfg,f:0,p:[newFighter(0,cfg.p1.ch,cfg.p1.sa,cfg.p1.pal,STAGE/2-70,1),newFighter(1,cfg.p2.ch,cfg.p2.sa,cfg.p2.pal,STAGE/2+70,-1)],proj:[],fx:[],snd:[],hitstop:0,atkFreeze:-1,freeze:0,freezeBy:-1,shake:0,flash:0,flashC:'',slow:0,cam:STAGE/2-W/2,timer:99*60,round:1,phase:'intro',pf:0,msg:null,over:null,log:{jumps:0,lows:0,fire:0,throws:0,n:0}};
  for(const f of G.p){f.rpCool=0;f.chainN=0;f.techWin=0}return G}
function resetRound(G){const w=[G.p[0].wins,G.p[1].wins];const cfg=G.cfg;G.p=[newFighter(0,cfg.p1.ch,cfg.p1.sa,cfg.p1.pal,STAGE/2-70,1),newFighter(1,cfg.p2.ch,cfg.p2.sa,cfg.p2.pal,STAGE/2+70,-1)];G.p.forEach((f,i)=>{f.wins=w[i];f.meter=G.keepMeter?G.keepMeter[i]:0;f.rpCool=0;f.chainN=0;f.techWin=0});G.proj=[];G.fx=[];G.timer=99*60;G.phase='intro';G.pf=0;G.hitstop=0;G.freeze=0;G.slow=0}

/* one simulation frame. inputs: [bits for p1, bits for p2] */
function step(G,inputs){G.f++;G.snd.length=0;
  for(let i=0;i<2;i++){const f=G.p[i],b=G.phase==='fight'?inputs[i]:0,prev=f.hist[0];f.hist.pop();f.hist.unshift(b);const np=b&~prev&BTN,nd=b&~prev&(U|D|L|R);for(const bit of [U,D,L,R])if(nd&bit)f.tap[bit]=f.live+1;if(!(G.hitstop>0))f.buf.forEach(e=>e.age++);f.buf=f.buf.filter(e=>e.age<12);if(np)f.buf.unshift({b:np,age:0,used:false})}
  for(const e of G.fx)e.f++;G.fx=G.fx.filter(e=>e.f<(e.t==='super'?40:16));if(G.msg&&++G.msg.f>50)G.msg=null;if(G.shake>0)G.shake-=.6;if(G.flash>0)G.flash--;
  if(G.phase==='intro'){if(++G.pf>80){G.phase='fight';G.pf=0}return}
  if(G.phase==='ko'){G.pf++;if(G.slow>0){G.slow--;if(G.f%2)return}for(const f of G.p){if(f.air||f.st==='airhit')stepFighter(G,f,G.p[1-f.id]);else f.f++}push(G);if(G.pf>150){const [a,b]=G.p;if(a.wins>=2||b.wins>=2||G.cfg.training){G.over={winner:a.wins>=2?0:b.wins>=2?1:-1,perfect:G.perfect}}else{G.round++;G.keepMeter=[a.meter,b.meter];resetRound(G)}}return}
  if(G.freeze>0){G.freeze--;return}
  if(G.hitstop>0){G.hitstop--;if(G.atkFreeze>=0&&G.hitstop<10){const a=G.p[G.atkFreeze];}if(G.hitstop===0)G.atkFreeze=-1;
    // inputs still buffer during hitstop; parry taps too
    return}
  if(G.slow>0){G.slow--;if(G.f%2)return}
  const [p,q]=G.p;stepFighter(G,p,q);stepFighter(G,q,p);contact(G);push(G);
  for(const f of G.p){if(f.advT){f.adv=f.advT;f.advT=null}}
  if(!G.cfg.training){G.timer--}
  if(G.cfg.training){for(const f of G.p){if(f.combo===0&&f.hp<f.c.hp&&actionable(f)){f.hp=Math.min(f.c.hp,f.hp+12);f.red=f.hp}if(G.cfg.infMeter)f.meter=f.sa.bar*f.sa.stocks;if(f.hp<=0){f.hp=1}}}
  for(const f of G.p)if(actionable(f)&&f.combo&&!f.comboEnd){f.comboT=40;f.comboEnd=1}
  const dead=G.p.filter(f=>f.hp<=0);if((dead.length||G.timer<=0)&&!G.cfg.training){let w=-1;if(dead.length===1)w=1-dead[0].id;else if(!dead.length)w=p.hp/p.c.hp===q.hp/q.c.hp?-1:(p.hp/p.c.hp>q.hp/q.c.hp?0:1);
    if(w>=0){G.p[w].wins++;G.perfect=G.p[w].hp>=G.p[w].c.hp}else{p.wins++;q.wins++}G.phase='ko';G.pf=0;G.koBy=w;G.msg={t:dead.length?'K.O.':'TIME',f:-60,id:-1};G.snd.push('ko');for(const f of dead)if(!f.air){f.air=true;f.vy=4.5;f.vx=-f.face*2.4;f.kdNext=1;start(f,'airhit')}}}

/* ---------- AI: reads the same state the player sees, with a delay and error rate set by level; adapts to habits ---------- */
function makeAI(level){const L=clamp(level,1,8),t=(L-1)/7;return{L,react:Math.round(lerp(18,5,t)),block:lerp(.3,.92,t),parry:L<3?0:lerp(.06,.5,(L-3)/5),aa:lerp(.12,.85,t),combo:lerp(.1,.9,t),aggr:lerp(.35,.8,t),plan:null,planT:0,hold:0,holdBits:0,seen:0,hab:{jump:0,low:0,fire:0,n:1}}}
function aiInput(G,A,me,op){const F=fwd(me),B=bck(me),dist=Math.abs(op.x-me.x),hab=A.hab;let out=0;const rnd=Math.random;
  // learn habits
  if(op.st==='prejump'&&op.f===1){hab.jump++;hab.n++}if(op.st==='attack'&&op.f===1){hab.n++;if(op.mv.lvl==='l')hab.low++;if(op.mv.proj)hab.fire++}
  const jr=hab.jump/hab.n,lr=hab.low/hab.n,fr=hab.fire/hab.n;
  if(A.hold>0){A.hold--;return A.holdBits}
  const hold=(bits,n)=>{A.hold=n;A.holdBits=bits;return bits};
  if(!actionable(me)&&me.st!=='block'&&me.st!=='air'){if(me.st==='attack'&&me.connected&&me.mv.cancel&&rnd()<A.combo*.25){me.cmd=me.meter>=me.sa.bar&&rnd()<.5?{t:'super'}:{t:'spec',k:rnd()<.5?'qcfP':'dpP',ex:me.meter>=EX_COST&&rnd()<.3}}
    if(me.st==='attack'&&me.connected&&me.tcI>0&&rnd()<A.combo*.3){const t=me.c.tcs[me.tcC]||[];return BT[t[me.tcI]?t[me.tcI].slice(1):'LP']}
    if(me.st==='thrown'&&rnd()<A.block*.12)return LP|LK;if(me.st==='dizzy')return G.f%2?LP|L:HP|R;return 0}
  // defense against a strike that is about to land
  const threat=op.st==='attack'&&!op.mv.proj&&op.mv.lvl!=='t'&&dist<(op.mv.hb[0]+op.mv.hb[2]+30+(op.mv.adv||0)*10),framesTo=threat?op.mv.su-op.f:99;
  const inc=G.proj.find(pr=>pr.own===op.id&&Math.abs(pr.x-me.x)<90&&sign(pr.vx)===sign(me.x-pr.x));
  if(threat&&framesTo<=A.react&&!me.air){const pp=A.parry*(1+(op.mv.lvl==='l'?lr:0));if(framesTo<=1&&framesTo>=0&&rnd()<pp*.6&&me.pCool===0)return op.mv.lvl==='l'?D:F;
    if(rnd()<A.block||me.st==='block'){const low=op.mv.lvl==='l'||(op.mv.lvl!=='o'&&rnd()<.25+lr);return B|(low&&op.mv.lvl!=='o'?D:0)}}
  if(inc&&!me.air){const d2=Math.abs(inc.x-me.x);if(d2<16&&rnd()<A.parry*(1+fr*2)&&me.pCool===0)return F;if(d2<60&&rnd()<A.block)return B;if(d2>50&&rnd()<.03*A.L)return U|F}
  // anti-air
  if(op.air&&op.vy<1&&dist<74&&!me.air&&rnd()<A.aa*(.5+jr*2)*.18){const k=me.c.specs.dpP;if(k&&rnd()<.7){me.cmd={t:'spec',k:'dpP',ex:false};return 0}return D|HP}
  if(me.air){if(dist<60&&me.vy<0&&rnd()<.3)return rnd()<.5?HK:HP;return 0}
  if(op.st==='down'||op.st==='wake'){return dist>60?F:(rnd()<.05?D:0)}
  if(op.st==='dizzy'&&dist<50){me.cmd=me.meter>=me.sa.bar?{t:'super'}:null;return rnd()<.5?HP:HK}
  // offense by range
  A.planT--;if(A.planT<=0){A.planT=10+Math.floor(rnd()*26);const r=rnd();A.plan=dist>150?(r<A.aggr?'in':r<A.aggr+.2?'zone':'wait'):dist>62?(r<.4*A.aggr+.2?'in':r<.6?'poke':r<.75?'zone':r<.85?'jump':'wait'):(r<.42?'press':r<.56?'throw':r<.68?'low':r<.76?'over':r<.88?'back':'spec')}
  switch(A.plan){
    case'in':return dist>140&&rnd()<.04*A.L?hold(0,1)|F:F;
    case'zone':if(me.c.specs.qcfP==='fireball'&&dist>90&&rnd()<.08){me.cmd={t:'spec',k:'qcfP',ex:me.meter>=me.sa.bar*.9&&rnd()<.2};A.planT=0;return 0}if(me.c.specs.qcfP!=='fireball'&&dist<130&&rnd()<.05){me.cmd={t:'spec',k:'qcfP',ex:false};A.planT=0;return 0}return dist<100?B:0;
    case'poke':if(dist<70&&rnd()<.14){A.planT=0;const r=rnd();return r<.3?HK:r<.55?D|MK:r<.75?MK:r<.9?MP:D|LK}return dist>58?F:0;
    case'jump':A.planT=0;return U|F;
    case'press':if(rnd()<.2){const r=rnd(),t0=me.c.tcs[0];if(t0&&r<.3)return BT[t0[0].slice(1)];if(me.c.cmd.length&&r<.42){const m=me.c.cmd.filter(q=>!q.air)[0];if(m)return(m.dir==='f'?F:B)|BT[m.btn]}return r<.6?LP:r<.8?MP:HP}return dist>36?F:0;
    case'low':if(dist<52){A.planT=0;const r=rnd();return D|(r<.4?LK:r<.75?MK:HK)}return F;
    case'throw':if(dist<34){A.planT=0;if(me.c.specs.qcbK==='cmdgrab'&&rnd()<.5){me.cmd={t:'spec',k:'qcbK',ex:false};return 0}return LP|LK}return F;
    case'over':if(dist<48){A.planT=0;const m=me.c.cmd.find(q=>!q.air&&q.mv.lvl==='o');return m&&rnd()<.5?(m.dir==='f'?F:B)|BT[m.btn]:MP|MK}return F;
    case'spec':A.planT=0;{const ks=Object.keys(me.c.specs).filter(k=>k!=='dpP');me.cmd={t:'spec',k:ks[Math.floor(rnd()*ks.length)],ex:me.meter>=EX_COST&&rnd()<.25}}return 0;
    case'back':return B;
    default:return rnd()<.02?D:0}}
/* training dummy */
function dummyInput(G,mode,me,op,T){const B=bck(me),F=fwd(me);T.t=(T.t||0)+1;switch(mode){case'crouch':return D;case'jump':return actionable(me)?U:0;case'block':return op.st==='attack'||G.proj.length?(B|((op.mv&&op.mv.lvl==='l')?D:0)):0;
  case'fireball':if(actionable(me)&&T.t%90===0){me.cmd={t:'spec',k:'qcfP',ex:false}}return 0;
  case'string':{const d=Math.abs(op.x-me.x);if(d>40)return F;const k=T.t%100;const t0=me.c.tcs[0];if(k===1)return t0?BT[t0[0].slice(1)]:LP;if(me.st==='attack'&&me.connected){const t=me.c.tcs[me.tcC]||[];if(me.tcI>0&&t[me.tcI])return BT[t[me.tcI].slice(1)];if(!t0)return G.f%2?LP:0}return 0}
  case'lows':{const d=Math.abs(op.x-me.x);if(d>40)return F;return T.t%70===1?D|LK:T.t%70===36?D|HK:0}
  default:return 0}}

/* ---------- poses: joint angles in degrees. 0 = limb hangs straight down, positive = toward the opponent ---------- */
const WINDUP={jab:'jabW',cross:'crossW',lowk:'kickW',roundhouse:'kickW',fireball:'fireW',upper:'crouch',sweep:'crouch',clowk:'crouch',cjab:'crouch',cupper:'crouch',overhand:'crossW',shoulder:'crossW',grab:'jabW',leap:'prejump'};
/* the animation a fighter is in when not attacking: the same names are rows in the sprite sheet */
function stateAnim(f){switch(f.st){case'walk':return f.wd<0?'walkB':'walk';case'crouch':return f.f<6?'crouching':'crouch';case'prejump':return'prejump';case'air':return f.vy>1.4?'air':f.vy>-1.4?'apex':'fall';case'dashF':return'dashF';case'dashB':return'dashB';case'land':return'land';
  case'hit':return f.crB?'hitlo':'hit';case'block':return f.crB?'cblock':'block';case'airhit':return'airhit';case'thrown':return'thrown';case'down':case'ko':return f.air?'airhit':'down';case'wake':return'wake';
  case'dizzy':case'freeze':return'dizzy';case'parry':return f.parLo?'parryLo':'parry'}return'idle'}
/* a fighter's own version of a pose: its stance for idle, and that stance's arms carried into the walk */
const windOf=(c,p)=>c&&c.poses&&c.poses[p+'~w']?p+'~w':WINDUP[p];
function pz(c,name){const o=c&&c.poses;if(o&&o[name])return o[name];if(o&&o.idle&&/^walk/.test(name)){const b=POSE[name],i=o.idle;return Object.assign({},b,{aF:i.aF,aB:i.aB,lean:i.lean+2,head:i.head,dy:b.dy+i.dy*.5})}return POSE[name]}
function poseOf(G,f){const t=f.f,c=f.c;if(f.st==='attack'){const mv=f.mv,p=mv.pose;if(t<=mv.su)return pz(c,windOf(c,p))||pz(c,'idle');if(t<=mv.su+mv.ac+(mv.air?99:3))return pz(c,p);return mv.cr?POSE.crouch:mv.rise||mv.hop?POSE.fall:pz(c,'idle')}
  const a=stateAnim(f);if(a==='idle')return G.phase==='ko'&&G.koBy===f.id&&G.pf>40?POSE.win:pz(c,Math.floor(G.f/22)%2?'idle':'idle2');if(a==='walk'||a==='walkB')return pz(c,['walk1','walkP1','walk2','walkP2'][Math.floor(f.walkT/(7*c.body.h))%4]);if(a==='dizzy')return Math.floor(G.f/14)%2?POSE.dizzy:POSE.dizzy2;
  return POSE[a==='crouching'?'crouch':a==='apex'?'apex':a]||pz(c,'idle')}
/* The built-in figure's pose this frame, worked out continuously so nothing snaps: breathing, a rolling walk cycle,
   a jump that follows its own speed, and attacks that wind up, strike and ease back through startup / active / recovery. */
function livePose(G,f){const c=f.c,Q=POSE,cp=a=>JSON.parse(JSON.stringify(a)),mix=(a,b,t)=>blendPose(cp(a),b,clamp(t,0,1)),ez=t=>t*t*(3-2*t),out=t=>1-(1-t)*(1-t);
  const along=(keys,t)=>{const u=((t%1)+1)%1*keys.length,k=Math.floor(u);return mix(keys[k],keys[(k+1)%keys.length],ez(u-k))};
  const br=.5-.5*Math.cos(G.f*.075+f.id*1.7),rest=mix(pz(c,'idle'),pz(c,'idle2'),br),crouch=mix(Q.crouch,Q.crouch2,br),t=f.f;
  if(f.st==='attack'){const mv=f.mv,A=pz(c,mv.pose)||rest,base=mv.cr?crouch:(mv.air||mv.rise||mv.hop)?Q.fall:rest,w=pz(c,windOf(c,mv.pose))||base;
    if(t<=mv.su){const u=t/Math.max(1,mv.su);return u<.55?mix(base,w,out(u/.55)):mix(w,A,Math.pow((u-.55)/.45,2)*.9)}          // wind up, then whip toward the strike
    if(t<=mv.su+mv.ac){const u=(t-mv.su)/Math.max(1,mv.ac),o=cp(A);o.lean+=4*(1-u);o.dx=(o.dx||0)+2*(1-u);return o}               // strike, with a little follow-through
    if(mv.air)return mix(A,Q.fall,clamp((t-mv.su-mv.ac)/10,0,.7));return mix(A,base,ez(clamp((t-mv.su-mv.ac)/Math.max(1,mv.re)*1.1,0,1)))}   // ease back to guard
  switch(f.st){
    case'walk':{const ph=f.walkT/(30*c.body.h);return along(['walk1','walkP1','walk2','walkP2'].map(k=>pz(c,k)),f.wd<0?-ph:ph)}
    case'crouch':return mix(rest,crouch,out(clamp(t/6,0,1)));
    case'prejump':return mix(rest,Q.prejump,out(clamp(t/3,0,1)));
    case'air':return f.vy>0?mix(Q.apex,Q.air,clamp(f.vy/(c.jump*.8),0,1)):mix(Q.apex,mix(Q.fall,Q.fall2,br),clamp(-f.vy/3.5,0,1));
    case'land':return mix(Q.land,rest,ez(clamp(t/8,0,1)));
    case'dashF':return mix(rest,Q.dashF,Math.sin(clamp(t/14,0,1)*Math.PI)*.9+.1);case'dashB':return mix(rest,Q.dashB,Math.sin(clamp(t/16,0,1)*Math.PI)*.9+.1);
    case'hit':{const h=f.crB?Q.hitlo:Q.hit;return mix(h,f.crB?crouch:rest,ez(clamp((t-5)/16,0,.65)))}
    case'block':return mix(f.crB?crouch:rest,f.crB?Q.cblock:Q.block,out(clamp(t/3,0,1)));
    case'airhit':case'thrown':return mix(Q.airhit,Q.thrown,.3+.3*Math.sin(G.f*.25));
    case'down':case'ko':return f.air?mix(Q.airhit,Q.thrown,.3):Q.down;
    case'wake':{const u=clamp(t/22,0,1);return u<.5?mix(Q.wake,Q.crouch,ez(u*2)):mix(Q.crouch,rest,ez(u*2-1))}
    case'dizzy':case'freeze':return along([Q.dizzy,rest,Q.dizzy2,rest],G.f/70);
    case'parry':return mix(f.parLo?Q.parryLo:Q.parry,f.parLo?crouch:rest,ez(clamp((t-8)/10,0,.5)))}
  if(G.phase==='ko'&&G.koBy===f.id&&G.pf>40)return mix(Q.win,Q.win2,.5-.5*Math.cos(G.f*.12));
  return rest}
/* which sprite frame to show: {row, col}. Attacks step through their row by Startup / Active / Recovery. */
function spriteFrame(G,f,anims){if(f.st==='attack'){const mv=f.mv,a=anims[mv.pose]||anims.idle,t=f.f;const ph=t<=mv.su?(t-1)/Math.max(1,mv.su):t<=mv.su+mv.ac?1+(t-mv.su-1)/Math.max(1,mv.ac):2+Math.min(.999,(t-mv.su-mv.ac-1)/Math.max(1,mv.re));return{row:a.row,col:clamp(Math.floor(clamp(ph,0,2.999)/3*a.frames),0,a.frames-1)}}
  let n=stateAnim(f);if(n==='idle'&&anims.win&&((G.phase==='ko'&&G.koBy===f.id&&G.pf>40)||(G.phase==='intro'&&G.pf<46)))n='win';
  const a=anims[n]||anims.idle;let c=0;
  if(n==='walk'||n==='walkB')c=Math.floor(f.walkT/(30*f.c.body.h)*a.frames)%a.frames;else if(a.loop)c=Math.floor((n==='idle'||n==='crouch'||n==='win'||n==='dizzy'?G.f:f.f)*(a.fps||6)/60)%a.frames;else if(a.fps)c=Math.min(a.frames-1,Math.floor(f.f*a.fps/60));return{row:a.row,col:c}}
/* the pose the built-in figure uses for one cell of the sheet (this is what the template sheets are baked from) */
function cellPose(name,i,n,c){const cp=a=>JSON.parse(JSON.stringify(a)),mix=(a,b,t)=>blendPose(cp(a),b,t),I=pz(c,'idle'),I2=pz(c,'idle2'),Q=POSE;
  /* along(keys, t): walk through a list of key poses; loop=true comes back round to the first */
  const along=(keys,t,loop)=>{const m=loop?keys.length:keys.length-1,u=clamp(t,0,.9999)*m,k=Math.floor(u);return mix(keys[k],keys[(k+1)%keys.length],u-k)},lp=keys=>along(keys,i/n,true),ln=keys=>along(keys,n>1?i/(n-1):0,false);
  switch(name){
    case'idle':return lp([I,mix(I,I2,.7),I2,mix(I,I2,.4)]);
    case'walk':return lp(['walk1','walkP1','walk2','walkP2'].map(k=>pz(c,k)));case'walkB':return lp(['walk1','walkP2','walk2','walkP1'].map(k=>pz(c,k)));
    case'crouching':return ln([mix(I,Q.crouch,.45),mix(I,Q.crouch,.85)]);case'crouch':return lp([Q.crouch,Q.crouch2]);
    case'block':return ln([mix(I,Q.block,.6),Q.block]);case'cblock':return ln([mix(Q.crouch,Q.cblock,.6),Q.cblock]);
    case'prejump':return ln([mix(I,Q.prejump,.6),Q.prejump]);case'air':return ln([mix(Q.prejump,Q.air,.6),Q.air]);case'apex':return Q.apex;case'fall':return lp([Q.fall,Q.fall2]);case'land':return ln([Q.land,mix(Q.land,I,.55)]);
    case'dashF':return ln([mix(I,Q.dashF,.6),Q.dashF,mix(Q.dashF,I,.5)]);case'dashB':return ln([mix(I,Q.dashB,.6),Q.dashB,mix(Q.dashB,I,.5)]);
    case'hit':return ln([Q.hit,mix(Q.hit,I,.25),mix(Q.hit,I,.6)]);case'hitlo':return ln([Q.hitlo,mix(Q.hitlo,I,.25),mix(Q.hitlo,I,.6)]);case'airhit':return lp([Q.airhit,mix(Q.airhit,Q.thrown,.3)]);
    case'wake':return ln([Q.wake,mix(Q.wake,Q.crouch,.6),Q.crouch,mix(Q.crouch,I,.6)]);case'dizzy':return lp([Q.dizzy,I,Q.dizzy2,I]);
    case'parry':return ln([Q.parry,mix(Q.parry,I,.3)]);case'parryLo':return ln([Q.parryLo,mix(Q.parryLo,Q.crouch,.3)]);case'thrown':return lp([Q.thrown,Q.airhit]);case'win':return lp([Q.win,Q.win2]);}
  if(n>=3&&pz(c,name)){const A=pz(c,name),cr=/^c[LMH]|^cjab|^cupper|^clowk|sweep/.test(name),airy=/^j/.test(name)||(name==='cmd1'&&c.cmd[1]&&c.cmd[1].air),rest=cr?Q.crouch:airy?Q.fall:I,w=pz(c,windOf(c,name))||rest,third=n/3,k=Math.floor(i/third),u=(i-k*third)/third;   // startup / active / recovery
    /* anticipation -> explosive strike -> follow-through -> settle */
    if(k===0)return u<.5?mix(rest,w,.4+u*1.2):mix(w,A,-.14*(u-.5)*2);          // reach the wind-up early, then coil a little further away from the target
    if(k===1){if(u<.3){const o=mix(w,A,1.1);o.dx=(o.dx||0)+2;return o}return A}   // snap past the target on the first frame, then hold
    return u<.3?mix(A,rest,-.06):mix(A,rest,.15+(u-.3)/.7*.85)}                  // carry through, then ease back to guard
  return pz(c,name)||I}
const AIR_CELLS={air:1,apex:1,fall:1,airhit:1,jpunch:1,jkick:1,thrown:1,jLP:1,jMP:1,jHP:1,jLK:1,jMK:1,jHK:1};
function blendPose(a,b,t){if(!a)return JSON.parse(JSON.stringify(b));const m=(x,y)=>x+(y-x)*t;return{lean:m(a.lean,b.lean),head:m(a.head,b.head),aF:[m(a.aF[0],b.aF[0]),m(a.aF[1],b.aF[1])],aB:[m(a.aB[0],b.aB[0]),m(a.aB[1],b.aB[1])],lF:[m(a.lF[0],b.lF[0]),m(a.lF[1],b.lF[1])],lB:[m(a.lB[0],b.lB[0]),m(a.lB[1],b.lB[1])],dy:m(a.dy,b.dy),dx:m(a.dx,b.dx)}}

/* ---------- view ---------- */
const SHEETS={};
/* ============================ 2D SPRITE SHEETS: chroma key + automatic slicer ============================
   A sheet is a handful of poses painted on a flat magenta (#FF00FF) background, in any layout.
   keySheet() works on raw RGBA pixels (no DOM, so it can be tested on its own):
     1. background = R > 200 && B > 200 && G < 80, made transparent;
     2. the two pixels next to the background are "un-mixed": whatever share of magenta they carry is taken back out and
        becomes transparency, so black outlines keep a soft edge with no pink fringe;
     3. poses are found as connected blobs of what is left, and sorted top to bottom, then left to right;
     4. each pose gets a foot anchor: anchorY = its lowest pixel, anchorX = the middle of the boot soles (the pixels in the
        bottom 6% of the pose), so the feet stay planted whatever the arms and hair are doing. */
/* The screen is still 384 x 216 game pixels, but the canvas holds RES x RES real pixels for each, so painted 2D sprites keep their detail. */
const RES=3;
const KEY_RGB=[255,0,255];
function keySheet(px,w,h,want){
  const N=w*h,bg=new Uint8Array(N);
  for(let i=0,p=0;i<N;i++,p+=4)if(px[p]>200&&px[p+2]>200&&px[p+1]<80){bg[i]=1;px[p+3]=0}
  /* edge feather: two rings of pixels round the background */
  let ring=bg;
  for(let pass=0;pass<2;pass++){const next=ring.slice();
    for(let y=0;y<h;y++)for(let x0=0;x0<w;x0++){const i=y*w+x0;if(ring[i])continue;
      if(!((x0>0&&ring[i-1])||(x0<w-1&&ring[i+1])||(y>0&&ring[i-w])||(y<h-1&&ring[i+w])))continue;
      const p=i*4,r=px[p],g=px[p+1],b=px[p+2],m=Math.min(r,b)-g;next[i]=1;
      if(m>24){const k=Math.min(1,m/250),a=1-k;      // k = how much of this pixel is background showing through
        if(a<.12){px[p+3]=0;bg[i]=1}
        else{px[p]=Math.max(0,Math.min(255,(r-k*KEY_RGB[0])/a));px[p+1]=Math.max(0,Math.min(255,(g-k*KEY_RGB[1])/a));px[p+2]=Math.max(0,Math.min(255,(b-k*KEY_RGB[2])/a));px[p+3]=Math.round(px[p+3]*a)}}}
    ring=next}
  /* any pink left anywhere inside (specks the painter missed) is pulled to neutral */
  for(let i=0,p=0;i<N;i++,p+=4){if(bg[i])continue;const r=px[p],g=px[p+1],b=px[p+2],m=Math.min(r,b)-g;if(m>60&&Math.abs(r-b)<50){px[p]=r-m*.85;px[p+2]=b-m*.85}}
  /* blobs, on a coarse grid (4 px cells) so it is quick */
  const C=4,gw=Math.ceil(w/C),gh=Math.ceil(h/C),cell=new Uint8Array(gw*gh);
  for(let y=0;y<h;y++)for(let x0=0;x0<w;x0++)if(!bg[y*w+x0])cell[(y>>2)*gw+(x0>>2)]=1;
  const lab=new Int32Array(gw*gh),boxes=[],st=[];
  for(let s0=0;s0<gw*gh;s0++){if(!cell[s0]||lab[s0])continue;const id=boxes.length+1,bx={x0:gw,y0:gh,x1:0,y1:0,n:0};lab[s0]=id;st.push(s0);
    while(st.length){const c=st.pop(),cx=c%gw,cy=(c-cx)/gw;bx.n++;if(cx<bx.x0)bx.x0=cx;if(cx>bx.x1)bx.x1=cx;if(cy<bx.y0)bx.y0=cy;if(cy>bx.y1)bx.y1=cy;
      for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){const nx=cx+dx,ny=cy+dy;if(nx<0||ny<0||nx>=gw||ny>=gh)continue;const n=ny*gw+nx;if(cell[n]&&!lab[n]){lab[n]=id;st.push(n)}}}
    boxes.push(bx)}
  boxes.sort((a,b)=>b.n-a.n);
  const big=boxes[0]?boxes[0].n:0;let keep=boxes.filter(b=>b.n>big*.12);if(want&&keep.length>want)keep=keep.slice(0,want);
  /* loose bits (a flying braid, a chain link) belong to the pose whose box they touch or sit nearest */
  for(const b of boxes){if(keep.includes(b)||b.n<3)continue;let best=null,bd=1e9;for(const k of keep){const dx=Math.max(0,k.x0-b.x1,b.x0-k.x1),dy=Math.max(0,k.y0-b.y1,b.y0-k.y1),d=Math.hypot(dx,dy);if(d<bd){bd=d;best=k}}
    if(best&&bd<=6){best.x0=Math.min(best.x0,b.x0);best.y0=Math.min(best.y0,b.y0);best.x1=Math.max(best.x1,b.x1);best.y1=Math.max(best.y1,b.y1)}}
  /* reading order: rows first (poses whose middles are within half a pose height share a row), then left to right */
  keep.sort((a,b)=>(a.y0+a.y1)-(b.y0+b.y1));const rows=[];
  for(const b of keep){const cy=(b.y0+b.y1)/2,r=rows.find(r=>Math.abs(r.cy-cy)<(b.y1-b.y0)*.5);if(r)r.items.push(b);else rows.push({cy,items:[b]})}
  const frames=[];
  for(const r of rows){r.items.sort((a,b)=>a.x0-b.x0);for(const b of r.items){
    /* exact bounds at full size */
    let X0=w,Y0=h,X1=-1,Y1=-1;const ax0=Math.max(0,b.x0*C),ay0=Math.max(0,b.y0*C),ax1=Math.min(w-1,b.x1*C+C-1),ay1=Math.min(h-1,b.y1*C+C-1);
    for(let y=ay0;y<=ay1;y++)for(let x0=ax0;x0<=ax1;x0++)if(px[(y*w+x0)*4+3]>40){if(x0<X0)X0=x0;if(x0>X1)X1=x0;if(y<Y0)Y0=y;if(y>Y1)Y1=y}
    if(X1<0)continue;
    const fh=Y1-Y0+1,band=Math.max(3,Math.round(fh*.06));let sx0=w,sx1=-1;
    for(let y=Y1-band+1;y<=Y1;y++)for(let x0=X0;x0<=X1;x0++)if(px[(y*w+x0)*4+3]>120){if(x0<sx0)sx0=x0;if(x0>sx1)sx1=x0}
    if(sx1<0){sx0=X0;sx1=X1}
    frames.push({x:X0,y:Y0,w:X1-X0+1,h:fh,ax:Math.round((sx0+sx1)/2)-X0,ay:fh-1})}}
  return frames}
const SHEET2D={};
function load2D(def){const src=def.src;let S=SHEET2D[src];if(S)return S;S=SHEET2D[src]={ok:false,frames:{},img:new Image()};
  S.img.onload=()=>{try{const w=S.img.naturalWidth,h=S.img.naturalHeight,cv=document.createElement('canvas');cv.width=w;cv.height=h;const g=cv.getContext('2d',{willReadFrequently:true});g.drawImage(S.img,0,0);
      const id=g.getImageData(0,0,w,h),fr=keySheet(id.data,w,h,def.order.length);g.putImageData(id,0,0);
      if(fr.length<def.order.length)throw new Error('found '+fr.length+' poses, expected '+def.order.length);
      def.order.forEach((name,i)=>{const f=fr[i],c=document.createElement('canvas');c.width=f.w;c.height=f.h;c.getContext('2d').drawImage(cv,f.x,f.y,f.w,f.h,0,0,f.w,f.h);S.frames[name]={cv:c,w:f.w,h:f.h,ax:f.ax,ay:f.ay,sx:f.x,sy:f.y}});
      S.scale=def.tall/S.frames[def.order[0]].h;S.sheet=cv;S.ok=true}
    catch(e){S.failed=true;S.err=String(e&&e.message||e);if(typeof console!=='undefined')console.warn('2D sheet '+src+': '+S.err)}};
  S.img.onerror=()=>{S.failed=true};S.img.crossOrigin='anonymous';   /* the sheet may be served from another origin (the site's file storage): without this the browser refuses to let us read its pixels */
  S.img.src=sheetURL(src);return S}
/* Which pose to show, and how to push it about: with six drawings, the movement between them is done by easing the picture
   itself: a lean back before a swing, a lunge and stretch as it lands, a recoil on impact, a squash on landing.
   Returns {k: pose name, ox, oy: offset in game pixels (ox = forward), sx, sy: stretch, rot: lean in radians (forward +)} */
function pose2D(G,f){const o={k:'idle',ox:0,oy:0,sx:1,sy:1,rot:0,br:0,sw:0,hw:0},ez=t=>t*t*(3-2*t),br=Math.sin(G.f/13);
  switch(f.st){
    case'attack':{const mv=f.mv,nm=f.mvName||'',t=f.f,thr=mv.lvl==='t'||mv.pose==='grab'&&!/palm/.test(nm),kick=/K$|kick|kf/i.test(nm);
      const pose=/palm/.test(nm)||mv.pose==='shoulder'?'palm':thr?'grab':nm==='Taunt'?'grab':kick?'walk':'punch',heavy=mv.dmg>=85||mv.spec||mv.sup,reach=heavy?7:3.5;
      if(t<=mv.su){const u=ez(t/Math.max(1,mv.su));o.k=mv.su>5&&u<.55?'idle':pose;o.ox=-reach*.6*Math.sin(u*Math.PI*.9);o.sx=1-.05*Math.sin(u*Math.PI);o.sy=1+.05*Math.sin(u*Math.PI);o.rot=-.05*Math.sin(u*Math.PI)}
      else if(t<=mv.su+mv.ac){const u=(t-mv.su)/Math.max(1,mv.ac);o.k=pose;o.ox=reach*(1-.25*u);o.sx=1+.07*(1-u);o.sy=1-.05*(1-u);o.rot=.04;
        if(G.hitstop>0&&f.connected){o.ox-=1.5;o.sx=.97;o.sy=1.03}}          // impact: the whole body jars back while the game holds its breath
      else{const u=ez(Math.min(1,(t-mv.su-mv.ac)/Math.max(1,mv.re)));o.k=u<.6?pose:'idle';o.ox=reach*.75*(1-u);o.sx=1+.02*(1-u)}
      if(mv.cr){o.sy*=.86;o.sx*=1.05}break}
    case'walk':{const ph=f.walkT/(13*f.c.body.h),st=Math.floor(ph)%2,u=ph%1;o.k=st?'walk':'idle';      // stride, plant, stride: the body dips as each boot lands and leans into the step
      o.oy=1.2-Math.abs(Math.sin(u*Math.PI))*2.4;o.rot=(st?.035:-.02)*Math.sin(u*Math.PI)*(f.wd<0?-1:1);o.sy=1-.03*Math.pow(1-Math.abs(Math.sin(u*Math.PI)),2);o.sx=2-o.sy;o.sw=1.2;o.hw=1;o.br=.5;break}
    case'dashF':o.k='walk';o.rot=.1;o.sx=1.05;o.sy=.96;break;
    case'dashB':o.k='walk';o.rot=-.08;break;
    case'crouch':{const u=Math.min(1,f.f/5);o.sy=1-.2*u;o.sx=1+.08*u;o.br=1;o.hw=.5;break}
    case'prejump':o.sy=.86;o.sx=1.1;break;
    case'air':o.k='walk';o.sy=1+Math.min(.07,Math.abs(f.vy)*.012);o.sx=2-o.sy;o.rot=f.vx*f.face*.02;break;
    case'land':{const u=Math.min(1,f.f/6);o.sy=.86+.14*u;o.sx=1.1-.1*u;break}
    case'block':{const u=Math.max(0,1-f.f/6);o.k='hit';o.ox=-2*u;o.rot=.1;o.sy=f.crB?.84:1;break}
    case'hit':{const u=Math.max(0,1-f.f/8);o.k='hit';o.ox=-3*u;o.rot=-.07*u;o.sx=1-.04*u;o.sy=(f.crB?.84:1)*(1+.04*u);break}
    case'dizzy':o.k='hit';o.rot=.06*Math.sin(G.f/9);o.sw=2;o.hw=1;break;
    case'airhit':o.k='hit';o.rot=-.5-Math.min(.6,f.f*.03);o.oy=-10;break;
    case'thrown':o.k='hit';o.rot=-.9;o.oy=-12;break;
    case'down':case'ko':o.k='hit';if(f.air){o.rot=-1.1;o.oy=-12}else{o.rot=-1.42;o.oy=-17;const u=Math.max(0,1-f.f/7);o.oy-=4*u*Math.abs(Math.sin(f.f*.9))}break;
    case'wake':{const u=ez(Math.min(1,f.f/14));o.k=u>.7?'idle':'hit';o.rot=-1.42*(1-u);o.oy=-17*(1-u);break}
    case'parry':o.k='palm';o.ox=1.5;break;
    default:o.br=2.2;o.sw=1;o.hw=.8;o.oy=.6*Math.max(0,br);o.sx=1+.012*br}
  if(o.k==='idle'&&f.st!=='attack'&&((G.phase==='ko'&&G.koBy===f.id&&G.pf>40)))o.k='grab';
  return o}
function sheetURL(src){return /^(data:|blob:|https?:|\/)/.test(src)?src:HERE+ASSETS.base.replace(/^\.\//,'')+src+VQ}
function loadSheet(src){let S=SHEETS[src];if(!S){S=SHEETS[src]={img:new Image(),ok:false};S.img.onload=()=>{S.ok=true};S.img.onerror=()=>{S.ok=false;S.failed=true};S.img.src=sheetURL(src)}return S}
const HEADS={};
function headOf(ch){const src=ASSETS.heads&&ASSETS.heads[ch];if(!src)return null;let Hd=HEADS[src];if(!Hd){Hd=HEADS[src]={img:new Image(),ok:false};Hd.done=new Promise(res=>{Hd.img.onload=()=>{Hd.ok=true;res()};Hd.img.onerror=()=>res()});Hd.img.src=sheetURL(src)}return Hd}
/* resolves once every head picture has loaded (or failed); used before baking template sheets */
function ready(){return Promise.all(Object.keys(CHARS).map(ch=>{const h=headOf(ch);return h?h.done:null}))}
const shade=(c,k)=>{const n=parseInt(c.slice(1),16),r=clamp((n>>16)*k,0,255)|0,g=clamp(((n>>8)&255)*k,0,255)|0,b=clamp((n&255)*k,0,255)|0;return'rgb('+r+','+g+','+b+')'};
/* the built-in jointed figure. (fx, fy) = where the feet meet the floor; mode: 'ground' plants the lower foot there, 'air' hangs the body above it, 'lie' lays it down */
function drawRig(x,c,palI,p,fx,fy,face,mode,flash,ch){const b=c.body,pal=c.pal[palI]||c.pal[0],skin=pal[0],top=pal[1],pants=pal[2],acc=pal[3],hair=pal[4],s=b.h,OUT='#14110f',rad=Math.PI/180;
  const limb=(x0,y0,ang,len,w,col)=>{const a=ang*rad,x1=x0+Math.sin(a)*len,y1=y0+Math.cos(a)*len;x.lineCap='round';x.strokeStyle=OUT;x.lineWidth=w+2;x.beginPath();x.moveTo(x0,y0);x.lineTo(x1,y1);x.stroke();x.strokeStyle=col;x.lineWidth=w;x.beginPath();x.moveTo(x0,y0);x.lineTo(x1,y1);x.stroke();return[x1,y1]};
  const drop=Math.max(Math.cos(p.lF[0]*rad)+Math.cos((p.lF[0]+p.lF[1])*rad),Math.cos(p.lB[0]*rad)+Math.cos((p.lB[0]+p.lB[1])*rad))*21*s;
  const hip=mode==='lie'?-7:mode==='air'?Math.min(-drop-4,-(46*s)+p.dy*s):-drop-4;
  x.save();x.translate(Math.round(fx+p.dx*face),Math.round(fy+hip));x.scale(face,1);
  const la=p.lean*rad,tl=28*s,sx=Math.sin(la)*tl,sy=-Math.cos(la)*tl,col=cc=>flash||cc;
  /* Anatomy. A arm, Lg leg and Ch chest size come from the fighter's body. Every limb is a tapered shape with a muscle
     belly on one side (biceps and thighs to the front, triceps and calves to the back), shaded underneath and lit on top. */
  const A=b.arm||1,Lg=b.leg||1,Ch=b.chest||1,up=b.sleeve?top:skin,lite=cc=>flash||shade(cc,1.2),dark=cc=>flash||shade(cc,.7);
  const seg=(x0,y0,ang,len,w0,w1,bul,cc,side)=>{const a=ang*rad,dx=Math.sin(a),dy=Math.cos(a),nx=dy,ny=-dx,x1=x0+dx*len,y1=y0+dy*len,mx=x0+dx*len*.4,my=y0+dy*len*.4,f1=w0/2+bul*(side>0?1:.3),f2=w0/2+bul*(side<0?1:.3);
    const path=()=>{x.beginPath();x.moveTo(x0+nx*w0/2,y0+ny*w0/2);x.quadraticCurveTo(mx+nx*f1,my+ny*f1,x1+nx*w1/2,y1+ny*w1/2);x.lineTo(x1-nx*w1/2,y1-ny*w1/2);x.quadraticCurveTo(mx-nx*f2,my-ny*f2,x0-nx*w0/2,y0-ny*w0/2);x.closePath()};
    x.lineJoin='round';path();x.strokeStyle=OUT;x.lineWidth=2;x.stroke();x.fillStyle=cc;x.fill();
    if(!flash){x.save();path();x.clip();x.lineCap='butt';x.strokeStyle=shade(cc,.7);x.lineWidth=Math.max(1.5,w0*.42);x.beginPath();x.moveTo(x0-nx*w0*.5,y0-ny*w0*.5);x.quadraticCurveTo(mx-nx*f2,my-ny*f2,x1-nx*w1*.5,y1-ny*w1*.5);x.stroke();
      x.strokeStyle=shade(cc,1.22);x.lineWidth=1;x.beginPath();x.moveTo(x0+dx*len*.18+nx*f1*.55,y0+dy*len*.18+ny*f1*.55);x.lineTo(x0+dx*len*.6+nx*f1*.5,y0+dy*len*.6+ny*f1*.5);x.stroke();x.restore()}
    return[x1,y1]};
  const knob=(cx,cy,r,cc)=>{x.fillStyle=cc;x.beginPath();x.arc(cx,cy,r,0,7);x.fill()},ball=(cx,cy,r,cc)=>{x.fillStyle=OUT;x.beginPath();x.arc(cx,cy,r+1,0,7);x.fill();knob(cx,cy,r,cc)};
  const leg=(a0,a1,cc,k0)=>{let k=seg(0,0,a0,21*s,9.6*Lg*k0,6.6*Lg*k0,1.7*Lg,cc,1);const kn=k;k=seg(k[0],k[1],a0+a1,21*s,6.8*Lg*k0,4.6*Lg*k0,1.7*Lg,cc,-1);knob(kn[0],kn[1],3*Lg*k0,cc);
    const sh=flash||(k0<1?shade(acc,.7):acc);x.lineCap='round';x.strokeStyle=OUT;x.lineWidth=6.5*Lg+2;x.beginPath();x.moveTo(k[0]-1,k[1]);x.lineTo(k[0]+7*s,k[1]+1);x.stroke();x.strokeStyle=sh;x.lineWidth=6.5*Lg;x.beginPath();x.moveTo(k[0]-1,k[1]);x.lineTo(k[0]+7*s,k[1]+1);x.stroke();   // shoe
    if(!flash){x.strokeStyle=shade(acc,.5);x.lineWidth=1.5;x.lineCap='butt';x.beginPath();x.moveTo(k[0]-3,k[1]+3*Lg);x.lineTo(k[0]+8*s,k[1]+3*Lg+1);x.stroke()}};
  const arm=(a0,a1,k0)=>{const cu=k0<1?dark(up):col(up),cs=k0<1?dark(skin):col(skin);let k=seg(sx,sy+1,a0,14*s,7.2*A*k0,5.6*A*k0,1.6*A,cu,1);const el=k;k=seg(k[0],k[1],a0+a1,13*s,5.9*A*k0,4.3*A*k0,1.3*A,cs,-1);knob(el[0],el[1],2.6*A*k0,cu);
    const a=(a0+a1)*rad,wx=k[0]-Math.sin(a)*3.2*s,wy=k[1]-Math.cos(a)*3.2*s;x.lineCap='butt';x.strokeStyle=flash||(k0<1?shade(acc,.7):acc);x.lineWidth=4.9*A*k0;x.beginPath();x.moveTo(wx,wy);x.lineTo(k[0],k[1]);x.stroke();   // wrist wrap
    ball(k[0]+Math.sin(a)*1.5,k[1]+Math.cos(a)*1.5,3.5*A*k0,cs);if(!flash){x.strokeStyle=shade(skin,.6);x.lineWidth=1;x.beginPath();x.arc(k[0]+Math.sin(a)*1.5,k[1]+Math.cos(a)*1.5,2*A*k0,a-.2,a+2.2);x.stroke()}x.lineCap='round'};   // fist with a knuckle line
  leg(p.lB[0],p.lB[1],dark(pants),.92);arm(p.aB[0],p.aB[1],.9);
  {const nx=Math.cos(la),ny=Math.sin(la),hw=5.6*Math.sqrt(Ch)+1.2,cw=7.8*Ch+1,lat=6.8*Ch,pt=(t,o)=>[sx*t+nx*o,-2+(sy+2)*t+ny*o];
    const F=[[0,hw],[.34,hw*.86],[.6,cw],[.84,cw*.98],[1,cw*.62]],B=[[1,-lat*.7],[.74,-lat],[.36,-hw*.82],[0,-hw]];
    const path=()=>{x.beginPath();F.concat(B).forEach((q,i)=>{const r=pt(q[0],q[1]);i?x.lineTo(r[0],r[1]):x.moveTo(r[0],r[1])});x.closePath()};
    x.lineJoin='round';path();x.strokeStyle=OUT;x.lineWidth=3;x.stroke();x.fillStyle=col(top);x.fill();
    if(!flash){x.save();path();x.clip();x.fillStyle=shade(top,.74);x.beginPath();[[1.05,-lat],[1.05,-lat*.25],[.5,-hw*.1],[-.05,-hw*.2],[-.05,-lat*1.2]].forEach((q,i)=>{const r=pt(q[0],q[1]);i?x.lineTo(r[0],r[1]):x.moveTo(r[0],r[1])});x.fill();   // shadow down the back
      x.strokeStyle=shade(top,.62);x.lineWidth=1.2;x.lineCap='round';let a=pt(.6,cw*.98),c2=pt(.55,cw*.5),e=pt(.63,cw*.08);x.beginPath();x.moveTo(a[0],a[1]);x.quadraticCurveTo(c2[0],c2[1],e[0],e[1]);x.stroke();   // under the chest
      x.lineWidth=1;for(const t of [.16,.3,.44]){a=pt(t,hw*.8);e=pt(t+.01,hw*.12);x.beginPath();x.moveTo(a[0],a[1]);x.lineTo(e[0],e[1]);x.stroke()}a=pt(.5,hw*.42);e=pt(.08,hw*.4);x.beginPath();x.moveTo(a[0],a[1]);x.lineTo(e[0],e[1]);x.stroke();   // stomach
      x.strokeStyle=shade(top,1.25);x.lineWidth=1.4;a=pt(.8,cw*.72);e=pt(.68,cw*.8);x.beginPath();x.moveTo(a[0],a[1]);x.lineTo(e[0],e[1]);x.stroke();x.restore()}
    const b0=pt(.02,hw+.5),b1=pt(.02,-hw-.5);x.strokeStyle=col(acc);x.lineWidth=3.2;x.lineCap='butt';x.beginPath();x.moveTo(b0[0],b0[1]);x.lineTo(b1[0],b1[1]);x.stroke();x.lineCap='round';   // belt
    ball(0,1,hw*.78,col(pants))}   // hips
  leg(p.lF[0],p.lF[1],col(pants),1);
  const ha=(p.lean+p.head)*rad,Hd=ch?headOf(ch):null,nl=4*s;
  if(Hd&&Hd.ok){seg(sx-1.5,sy+2,180-(p.lean+p.head)+8,nl+3,Math.min(11,6.4*A),Math.min(8,4.8*A),0,col(skin),1)}   // neck, thick at the shoulders, in the head's own skin colour
  ball(sx,sy+1,3.9*A,col(up));if(!flash){x.strokeStyle=shade(up,1.22);x.lineWidth=1;x.beginPath();x.arc(sx,sy+1,2.6*A,3.6,5.2);x.stroke()}   // shoulder
  arm(p.aF[0],p.aF[1],1);
  if(Hd&&Hd.ok){const im=Hd.img;x.save();x.translate(sx,sy);x.rotate(ha);x.imageSmoothingEnabled=false;if(flash)x.filter='brightness(3) saturate(.2)';x.drawImage(im,-Math.round(im.width/2),-Math.round(nl)-im.height+3);x.filter='none';x.restore()}   // pixel-art head: its open bottom edge sits on the neck
  if(!(Hd&&Hd.ok)){const hr=7.5*b.head*s,hcx=sx+Math.sin(ha)*(hr+3),hcy=sy-Math.cos(ha)*(hr+3);x.fillStyle=OUT;x.beginPath();x.arc(hcx,hcy,hr+1,0,7);x.fill();x.fillStyle=col(skin);x.beginPath();x.arc(hcx,hcy,hr,0,7);x.fill();
    x.fillStyle=col(hair);x.beginPath();x.arc(hcx-1,hcy-2,hr,Math.PI*.95,Math.PI*1.95);x.fill();x.fillStyle=col(acc);x.fillRect(hcx-hr,hcy-2,hr*2,2);x.fillStyle=OUT;x.fillRect(hcx+hr*.35,hcy,2,2)}
  x.restore()}
/* bake a template sheet for one fighter and colour, in exactly the layout SPRITE_ROWS describes. Returns a canvas. */
function exportSheet(ch,palI){const c=CHARS[ch],d=ASSETS.fighters[ch],cv=document.createElement('canvas');cv.width=d.frameW*SPRITE_COLS;cv.height=d.frameH*SPRITE_ROWS.length;const x=cv.getContext('2d');
  SPRITE_ROWS.forEach((r,row)=>{for(let i=0;i<r[1];i++){const name=r[0];x.save();x.beginPath();x.rect(i*d.frameW,row*d.frameH,d.frameW,d.frameH);x.clip();drawRig(x,c,palI||0,cellPose(name,i,r[1],c),i*d.frameW+d.anchorX,row*d.frameH+d.anchorY,1,name==='down'?'lie':AIR_CELLS[name]?'air':'ground',null,ch);x.restore()}});return cv}
function downloadSheet(ch,palI){const a=document.createElement('a');a.href=exportSheet(ch,palI||0).toDataURL('image/png');a.download=ASSETS.fighters[ch].sheets[palI||0]||(ch+'_sprites.png');a.click()}
const HUD_CSS='.fg-screen{container-type:inline-size}.fg-hud{position:absolute;inset:0;pointer-events:none;color:#fff;font-family:system-ui,sans-serif;font-weight:800;text-shadow:0 .15cqw 0 #000,0 0 .5cqw rgba(0,0,0,.8)}'+
'.fg-h{position:absolute;top:1.6%;width:43%;display:flex;gap:1cqw;align-items:flex-start}.fg-h0{left:1.6%}.fg-h1{right:1.6%;flex-direction:row-reverse;text-align:right}'+
'.fg-face{width:6.4cqw;height:6.4cqw;object-fit:contain;image-rendering:pixelated;background:rgba(10,10,30,.75);border:.3cqw solid #fff;border-radius:1cqw;flex:none}.fg-h1 .fg-face{transform:scaleX(-1)}.fg-hb{flex:1;min-width:0}'+
'.fg-hrow{display:flex;justify-content:space-between;align-items:center;font-size:2.1cqw;line-height:1.1}.fg-h1 .fg-hrow{flex-direction:row-reverse}.fg-name::after{content:attr(data-who);margin:0 .8cqw;padding:.1cqw .7cqw;border-radius:.6cqw;font-size:1.3cqw;background:#4dabf7;color:#06121f;text-shadow:none;vertical-align:.25cqw}.fg-h1 .fg-name::after{background:#ff6b6b}'+
'.fg-pips{display:flex;gap:.5cqw}.fg-pips i{width:1.5cqw;height:1.5cqw;border-radius:50%;background:rgba(0,0,0,.6);border:.2cqw solid #fff}.fg-pips i.on{background:#ffc800}'+
'.fg-life{position:relative;height:2.3cqw;margin-top:.4cqw;background:#3a0d0d;border:.3cqw solid #fff;border-radius:.5cqw;overflow:hidden}.fg-life i{position:absolute;top:0;bottom:0;right:0}.fg-h1 .fg-life i{right:auto;left:0}.fg-red{background:#ff5a5a;transition:width .5s .25s}.fg-hp{background:linear-gradient(#ffe066,#ffb400)}.fg-hp.low{background:linear-gradient(#ff9d5c,#ff4d4d)}'+
'.fg-sub{display:flex;align-items:center;gap:.6cqw;margin-top:.5cqw}.fg-h1 .fg-sub{flex-direction:row-reverse}.fg-lab{font-size:1.15cqw;letter-spacing:.06em;opacity:.9}.fg-bar{flex:1;height:.9cqw;background:rgba(0,0,0,.65);border-radius:.5cqw;overflow:hidden;display:flex}.fg-h0 .fg-bar{justify-content:flex-end}.fg-bar i{display:block;height:100%}.fg-stun i{background:#ff7a7a}.fg-stun.hot i{background:#fff}.fg-guard i{background:#69db7c}.fg-guard.hot i{background:#ffa94d}'+
'.fg-call{height:2.6cqw;margin-top:.4cqw;font-size:2cqw;color:#ffc800;opacity:0;transition:opacity .15s}.fg-call.on{opacity:1}.fg-call.blue{color:#bfe4ff}.fg-call.red{color:#ff8a8a}.fg-call.green{color:#8ce99a}'+
'.fg-timer{position:absolute;top:1.2%;left:50%;transform:translateX(-50%);min-width:7cqw;text-align:center;font:800 4.2cqw/1.25 ui-monospace,monospace;background:rgba(10,10,30,.8);border:.3cqw solid #fff;border-radius:1cqw}.fg-timer.low{color:#ff6b6b}'+
'.fg-big{position:absolute;left:0;right:0;top:36%;text-align:center;font-size:9cqw;letter-spacing:.04em;opacity:0}.fg-big.on{opacity:1}.fg-big.gold{color:#ffc800}'+
'.fg-m{position:absolute;bottom:2%;width:34%}.fg-m0{left:1.6%}.fg-m1{right:1.6%;text-align:right}.fg-mrow{display:flex;align-items:baseline;gap:.8cqw;font-size:1.5cqw}.fg-m1 .fg-mrow{flex-direction:row-reverse}.fg-stock{font-size:2.8cqw;line-height:1;color:#7cc4ff}.fg-tag{color:#ffc800}.fg-tag.go{animation:fgblink .5s steps(2) infinite}'+
'.fg-meter{display:flex;gap:.5cqw;margin-top:.3cqw}.fg-m1 .fg-meter{flex-direction:row-reverse}.fg-meter div{flex:1;height:1.5cqw;background:rgba(10,10,40,.85);border:.25cqw solid #fff;border-radius:.4cqw;overflow:hidden;display:flex}.fg-m1 .fg-meter div{justify-content:flex-end}.fg-meter i{display:block;height:100%;background:#3d8bff}.fg-meter div.full i{background:#9fd8ff}'+
'.fg-moves{position:absolute;left:8%;right:8%;top:20%;bottom:8%;display:none;overflow:hidden;padding:1.2cqw 2cqw;background:rgba(10,10,30,.9);border:.3cqw solid #fff;border-radius:1.2cqw;font-weight:600;font-size:1.55cqw;line-height:1.5;text-shadow:none;columns:2;column-gap:3cqw}.fg-moves.on{display:block}.fg-moves h4{margin:0 0 .4cqw;font-size:1.8cqw;color:#ffc800;column-span:all}.fg-moves div{display:flex;justify-content:space-between;gap:1.5cqw;break-inside:avoid;border-bottom:.1cqw solid rgba(255,255,255,.12)}.fg-moves b{font-weight:800}.fg-moves span{opacity:.85;text-align:right}'+
'.fg-hud{font-style:italic}.fg-face{border-radius:0;border-color:#ffd43b;box-shadow:0 0 0 .25cqw #1b1030}.fg-hb{display:flex;flex-direction:column}.fg-life{order:1;margin-top:0;height:2.6cqw;border-radius:0;border-color:#eef;background:#3a0d0d;box-shadow:0 0 0 .25cqw #1b1030,inset 0 .5cqw 0 rgba(255,255,255,.18);transform:skewX(-16deg)}.fg-h1 .fg-life{transform:skewX(16deg)}'+
'.fg-hp{background:linear-gradient(#c8ff7a,#3fd24a 45%,#16852b)}.fg-hp.low{background:linear-gradient(#ffe066,#ff8a1f)}.fg-red{background:#ff3b3b}.fg-sub{order:2}.fg-hrow{order:3;margin-top:.3cqw;text-transform:uppercase;letter-spacing:.04em}.fg-call{order:4;font-size:2.3cqw;text-transform:uppercase}.fg-bar{border-radius:0;transform:skewX(-16deg)}.fg-h1 .fg-bar{transform:skewX(16deg)}.fg-pips i{border-radius:0;transform:rotate(45deg)}'+
'.fg-timer{border-radius:0;border-color:#ffd43b;color:#ffd43b;background:#1b1030;text-shadow:.2cqw .2cqw 0 #c2410c,-.1cqw -.1cqw 0 #7a2a00;font-size:4.8cqw}.fg-timer.low{color:#ff6b6b}.fg-big{text-shadow:.4cqw .4cqw 0 #c2410c,0 0 1cqw #000}'+
'.fg-meter div{border-radius:0;transform:skewX(-16deg)}.fg-m1 .fg-meter div{transform:skewX(16deg)}.fg-stock{display:inline-block;min-width:3cqw;text-align:center;padding:0 .5cqw;border:.25cqw solid #fff;background:#1b1030;color:#ffd43b}.fg-stock.has{animation:fgblink .6s steps(2) infinite}.fg-num{padding:0 .6cqw;background:#ffd43b;color:#1b1030;text-shadow:none}'+
'@keyframes fgblink{50%{opacity:.35}}';
function injectStyle(){if(typeof document==='undefined'||document.getElementById('fg-style'))return;const st=document.createElement('style');st.id='fg-style';st.textContent='.fg-screen{position:relative}'+HUD_CSS;document.head.append(st)}
function mount(host,cfg){
  host.innerHTML='<div class="fg"><div class="fg-screen"><canvas width="'+W*RES+'" height="'+H*RES+'" class="fg-cv"></canvas><div class="fg-hud"></div></div><div class="fg-side"></div><div class="fg-touch" hidden><div class="fg-pad"><button data-b="'+U+'" class="u">▲</button><button data-b="'+L+'" class="l">◀</button><button data-b="'+R+'" class="r">▶</button><button data-b="'+D+'" class="d">▼</button></div><div class="fg-btns"><button data-b="'+LP+'">LP</button><button data-b="'+MP+'">MP</button><button data-b="'+HP+'">HP</button><button data-b="'+LK+'">LK</button><button data-b="'+MK+'">MK</button><button data-b="'+HK+'">HK</button></div></div></div>';
  injectStyle();ready();
  const root=host.firstChild,cv=root.querySelector('canvas'),x=cv.getContext('2d'),side=root.querySelector('.fg-side');x.imageSmoothingEnabled=false;
  const G=newGame(cfg);const AI=[cfg.p1.cpu?makeAI(cfg.p1.cpu):null,cfg.p2.cpu?makeAI(cfg.p2.cpu):null],dT={};
  const keys=new Set(),touch=new Set();let alive=true,raf=0,last=0,acc=0,paused=false,ended=false;
  const K1={KeyW:U,KeyS:D,KeyA:L,KeyD:R,KeyU:LP,KeyI:MP,KeyO:HP,KeyJ:LK,KeyK:MK,KeyL:HK,ArrowUp:U,ArrowDown:D,ArrowLeft:L,ArrowRight:R},K2={ArrowUp:U,ArrowDown:D,ArrowLeft:L,ArrowRight:R,Numpad4:LP,Numpad5:MP,Numpad6:HP,Numpad1:LK,Numpad2:MK,Numpad3:HK,Digit8:LP,Digit9:MP,Digit0:HP,KeyN:LK,KeyM:MK,Comma:HK};
  const two=cfg.mode==='2p';if(two){delete K1.ArrowUp;delete K1.ArrowDown;delete K1.ArrowLeft;delete K1.ArrowRight}
  const kd=e=>{if(e.code==='Escape'){paused=!paused;e.preventDefault();return}if(K1[e.code]||(two&&K2[e.code])||e.code==='Space'){keys.add(e.code);e.preventDefault()}},ku=e=>keys.delete(e.code),blur=()=>keys.clear();
  addEventListener('keydown',kd);addEventListener('keyup',ku);addEventListener('blur',blur);
  const tEl=root.querySelector('.fg-touch');if(matchMedia('(pointer:coarse)').matches)tEl.hidden=false;
  tEl.querySelectorAll('button').forEach(b=>{const v=+b.dataset.b;const on=e=>{e.preventDefault();touch.add(v)},off=e=>{e.preventDefault();touch.delete(v)};b.addEventListener('pointerdown',on);b.addEventListener('pointerup',off);b.addEventListener('pointerleave',off);b.addEventListener('pointercancel',off)});
  const read=(map)=>{let b=0;for(const k of keys)if(map[k])b|=map[k];return b};
  // sound: tiny synthesized blips, created on first input
  let ac=null;const beep=(type,f0,f1,dur,vol)=>{try{ac=ac||new (window.AudioContext||window.webkitAudioContext)();const o=ac.createOscillator(),g=ac.createGain();o.type=type;o.frequency.setValueAtTime(f0,ac.currentTime);o.frequency.exponentialRampToValueAtTime(Math.max(30,f1),ac.currentTime+dur);g.gain.setValueAtTime(vol,ac.currentTime);g.gain.exponentialRampToValueAtTime(.001,ac.currentTime+dur);o.connect(g).connect(ac.destination);o.start();o.stop(ac.currentTime+dur)}catch(e){}};
  const SND={hit:()=>beep('square',220,90,.08,.12),heavy:()=>{beep('sawtooth',160,50,.16,.18);beep('square',90,40,.2,.12)},block:()=>beep('triangle',520,300,.05,.1),parry:()=>{beep('sine',1200,1800,.12,.16);beep('triangle',900,1400,.18,.1)},super:()=>beep('sawtooth',200,900,.5,.14),whoosh:()=>beep('sine',500,200,.12,.06),grab:()=>beep('square',140,100,.1,.1),thud:()=>beep('sine',110,40,.2,.2),ko:()=>beep('sawtooth',400,60,.9,.18),dizzy:()=>beep('sine',900,500,.3,.08)};
  const inputLog=[];let lastIn=-1;
  /* sparks that fly off a hit (view only, never affects the fight) */
  const parts=[];
  const burst=(e)=>{const n=e.t==='heavy'?9:e.t==='hit'?5:e.t==='block'?2:e.t==='parry'||e.t==='rparry'?4:0;for(let i=0;i<n;i++){const a=Math.random()*6.283,v=1+Math.random()*(e.t==='heavy'?3.2:2.2);parts.push({x:e.x,y:e.y,vx:Math.cos(a)*v,vy:Math.sin(a)*v-1.6,life:22+Math.random()*16,col:e.t==='block'?'#9fd8ff':e.t==='parry'||e.t==='rparry'?'#bfe4ff':i%3?'#ffe066':'#ff9d3d'})}};
  function frame(){let i1=read(K1)|[...touch].reduce((a,b)=>a|b,0),i2=two?read(K2):0;
    step(G,[i1,i2]);if(!cfg.mute)for(const s of G.snd)SND[s]&&SND[s]();
    for(const e of G.fx)if(e.f===0)burst(e);for(const q of parts){q.x+=q.vx;q.y+=q.vy;q.vy+=.22;q.life--}for(let i=parts.length-1;i>=0;i--)if(parts[i].life<=0)parts.splice(i,1);
    if(G.over&&!ended){ended=true;setTimeout(()=>{if(alive&&cfg.onEnd)cfg.onEnd(Object.assign({},G.over,{stats:G.p.map(f=>f.stats)}))},500)}}
  /* drawing */
  /* sprite sheets: loaded once per file; a fighter falls back to the jointed figure until (or unless) its sheet loads */
  const sheetOf=(f)=>{const def=ASSETS.fighters[f.ch];if(!def||!def.sheets||!def.sheets.length)return null;const own=def.sheets[f.pal],src=own||def.sheets[0],S=loadSheet(src);return S.ok?{img:S.img,def,anims:def.anims||SPRITE_ANIMS,tint:!own&&f.pal>0?f.pal:0}:null};
  const tintCv=document.createElement('canvas'),tx=tintCv.getContext('2d');
  /* ---- cloth physics: belt ends (everyone) and the Tutor's tie are chains of points with gravity, drag and inertia ----
     Each chain hangs from a point on the sprite that the sprite studio recorded for every frame, so it trails on dashes,
     whips round on spins and kicks, flies up on rising moves and settles when the fighter does. Frozen during hitstop. */
  /* [hangs from, links, link length, colour (trim / top / a hex), thickness, 'chain'] : Boss's scarf, Speed's long sash, the Tutor's coat tails and stole, Stumper's belt chain */
  const CLOTH={ace:[['waist',4,3,'trim',2],['neck',8,3.2,'trim',3]],jab:[['waist',9,3,'trim',3]],tank:[['waist',7,3.2,'#c9ccd6',2,'chain']],coach:[['waist',7,3.4,'top',5],['waist',6,3.4,'top',4],['neck',5,3,'trim',2]]};
  function clothStep(f,fr,d,sc){const ANCH=window.PMFightAnchors,A=ANCH&&ANCH[f.ch],defs=CLOTH[f.ch];if(!A||!defs)return;const rowName=SPRITE_ROWS[fr.row]&&SPRITE_ROWS[fr.row][0],a=A[rowName];if(!a)return;const o=fr.col*4;f.cloth=f.cloth||defs.map(()=>null);
    defs.forEach((def,ci)=>{const k=def[0]==='waist'?0:2,ax=f.x+f.face*(a[o+k]-(ci&&def[0]==='waist'?5:0))*sc,ay=GY-f.y-a[o+k+1]*sc,n=def[1],L=def[2];let ch=f.cloth[ci];
      if(!ch||Math.abs(ch[0].x-ax)>50||Math.abs(ch[0].y-ay)>60){ch=f.cloth[ci]=Array.from({length:n},(_,i)=>({x:ax-f.face*i*.5,y:ay+i*L,px:ax-f.face*i*.5,py:ay+i*L}))}
      if(!(G.hitstop>0)&&!paused){for(let i=1;i<n;i++){const p=ch[i],vx=(p.x-p.px)*.9,vy=(p.y-p.py)*.9;p.px=p.x;p.py=p.y;p.x+=vx-f.face*.06;p.y+=vy+.38}
        ch[0].x=ax;ch[0].y=ay;for(let it=0;it<3;it++)for(let i=1;i<n;i++){const p=ch[i],q=ch[i-1],dx=p.x-q.x,dy=p.y-q.y,dl=Math.hypot(dx,dy)||1,k2=(dl-L)/dl;p.x-=dx*k2;p.y-=dy*k2;if(p.y>GY)p.y=GY}}})}
  function clothDraw(f,which){const defs=CLOTH[f.ch];if(!f.cloth||!defs)return;const pal=f.c.pal[f.pal]||f.c.pal[0];defs.forEach((def,ci)=>{if((def[0]==='neck')!==which)return;const ch=f.cloth[ci];if(!ch)return;const col=def[3]==='top'?pal[1]:!def[3]||def[3]==='trim'?pal[3]:def[3],th=def[4]||2,chain=def[5]==='chain';
      for(const pass of [0,1])for(let i=1;i<ch.length;i++){const a=ch[i-1],b=ch[i],steps=Math.ceil(Math.hypot(b.x-a.x,b.y-a.y));for(let s2=0;s2<=steps;s2++){const px=Math.round(a.x+(b.x-a.x)*s2/steps-G.cam),py=Math.round(a.y+(b.y-a.y)*s2/steps);if(chain&&(s2+i)%3===2)continue;if(pass===0){x.fillStyle='#14110f';x.fillRect(px-1,py-1,th+2,th+2)}else{x.fillStyle=(i===ch.length-1&&s2>steps/2)||(chain&&i%2)?shade(col,.75):col;x.fillRect(px,py,th,th)}}}})}
  const sheet2Of=f=>{const def=ASSETS.fighters[f.ch],d2=def&&def.sheet2d;if(!d2||f.pal>0&&!d2.allPals)return null;const S=load2D(d2);return S.ok?S:null};
  /* a painted 2D fighter: one keyed drawing, eased about by pose2D, with the arcade trimmings drawn round it */
  function draw2D(f,S,flash){const o=pose2D(G,f),fr=S.frames[o.k]||S.frames.idle,sc=S.scale,jit=G.hitstop>0&&(f.st==='hit'||f.st==='airhit')?(G.f%2?1:-1):0;
    const ex=f.st==='attack'&&f.ex,parry=f.st==='parry'||f.pSucc>0,sup=f.st==='attack'&&f.mv.sup,blk=f.st==='block'&&f.f<5;
    const tinted=col=>{if(tintCv.width<fr.w||tintCv.height<fr.h){tintCv.width=Math.max(tintCv.width,fr.w);tintCv.height=Math.max(tintCv.height,fr.h)}tx.globalCompositeOperation='source-over';tx.clearRect(0,0,fr.w,fr.h);tx.drawImage(fr.cv,0,0);tx.globalCompositeOperation='source-in';tx.fillStyle=col;tx.fillRect(0,0,fr.w,fr.h);tx.globalCompositeOperation='source-over'};
    /* the drawing is laid down in thin horizontal strips, and each strip can be nudged: the feet stay nailed to the floor while the
       chest rises and falls (br), the upper body sways (sw) and the top of the mane ripples (hw). That is what makes one drawing breathe. */
    const T=G.f,live=o.br||o.sw||o.hw,SH=6,NS=Math.ceil(fr.h/SH);
    const put=(im,dx,dy)=>{if(!live){x.drawImage(im,0,0,fr.w,fr.h,-fr.ax+dx/sc,-fr.ay+dy/sc,fr.w,fr.h);return}
      for(let i=0;i<NS;i++){const y0=i*SH,sh=Math.min(SH,fr.h-y0),v=1-(y0+sh/2)/fr.h,up=v<.3?0:(v-.3)/.7,e=up*up*(3-2*up),top=Math.max(0,(v-.74)/.26);
        const wx=o.sw*Math.sin(T/27)*e+o.hw*Math.sin(T/8-v*9)*top*top,wy=-o.br*(.5+.5*Math.sin(T/16))*e;
        x.drawImage(im,0,y0,fr.w,sh,-fr.ax+(dx+wx)/sc,-fr.ay+y0+(dy+wy)/sc,fr.w,sh+(i<NS-1?1.6:0))}};
    x.save();x.translate(Math.round(f.x-G.cam)+jit+f.face*o.ox,GY-f.y+o.oy);x.scale(f.face*sc*o.sx,sc*o.sy);if(o.rot)x.rotate(o.rot);x.imageSmoothingEnabled=true;x.imageSmoothingQuality='high';
    if(ex||sup||parry){tinted(parry?'#74c0fc':sup?'#ffe066':'#ffd43b');const r=sup&&G.f%4<2?2:1.2;x.globalAlpha=parry?.8:.95;for(let a=0;a<8;a++)put(tintCv,Math.cos(a*.785)*r,Math.sin(a*.785)*r);x.globalAlpha=1}
    put(fr.cv,0,0);
    if(flash||blk){tinted(flash||'#ffe066');x.globalAlpha=flash?.82:.4*(1-f.f/5);put(tintCv,0,0);x.globalAlpha=1}
    x.restore();x.imageSmoothingEnabled=false;
    if(f.pSucc>0){const u=1-f.pSucc/20,cx=f.x-G.cam,cy=GY-f.y-S.frames.idle.h*sc*.5;x.save();x.globalAlpha=1-u;x.strokeStyle='#74c0fc';x.lineWidth=2.4*(1-u)+.6;x.beginPath();x.ellipse(cx,cy,14+u*34,20+u*40,0,0,6.3);x.stroke();x.strokeStyle='#e7f5ff';x.lineWidth=.7;x.beginPath();x.ellipse(cx,cy,10+u*28,15+u*34,0,0,6.3);x.stroke();x.restore()}}
  function drawFighter(f){const flash=f.flash>0&&f.flash%2?f.flashC:null;const S2=sheet2Of(f);if(S2)return draw2D(f,S2,flash);const S=sheetOf(f);
    const jit=G.hitstop>0&&(f.st==='hit'||f.st==='airhit')?(G.f%2?1:-1):0;
    if(S){const d=S.def,fr=spriteFrame(G,f,S.anims);clothStep(f,fr,d,1);clothDraw(f,false);const sc0=(76*f.c.body.h)/d.standH,sc=Math.abs(sc0-1)<.03?1:sc0*(ASSETS.zoom||1)/(ASSETS.zoom||1);x.save();x.translate(Math.round(f.x-G.cam)+jit,Math.round(GY-f.y));x.scale(f.face*sc,sc);   // feet (anchor) sit on the floor line; flipped when facing left
      const sxp=fr.col*d.frameW,syp=fr.row*d.frameH,ex=f.st==='attack'&&f.ex,parry=f.st==='parry'||f.pSucc>0;
      /* a one-colour copy of this frame: used for the gold EX outline, the blue parry outline and the white hit flash (works in every browser, no canvas filters) */
      const solid=col=>{if(tintCv.width<d.frameW||tintCv.height<d.frameH){tintCv.width=d.frameW;tintCv.height=d.frameH}tx.globalCompositeOperation='source-over';tx.clearRect(0,0,d.frameW,d.frameH);tx.drawImage(S.img,sxp,syp,d.frameW,d.frameH,0,0,d.frameW,d.frameH);tx.globalCompositeOperation='source-in';tx.fillStyle=col;tx.fillRect(0,0,d.frameW,d.frameH)};
      /* afterimages: ghost copies of the last few frames trail behind dashes, EX moves, charging specials and Super Arts */
      const fast=f.st==='dashF'||f.st==='dashB'||(f.st==='attack'&&(f.ex||f.mv.sup||f.mv.adv>=4||f.mv.rise||f.mv.drift||(f.mv.hs>=HITSTOP.medium&&f.f>=f.mv.su-1&&f.f<=f.mv.su+f.mv.ac+2))),tr=f.trail||(f.trail=[]);
      if(fast&&G.hitstop<=0&&G.f%2===0){tr.unshift({x:f.x,y:f.y,sx:sxp,sy:syp,face:f.face});if(tr.length>4)tr.pop()}else if(!fast&&tr.length&&G.f%2===0)tr.pop();
      if(tr.length){x.restore();const tcol=f.st==='attack'&&f.mv.sup?'#ffe066':f.ex?'#ffd43b':f.ch==='coach'?'#74c0fc':'#c9b6ff';for(let i=tr.length-1;i>=0;i--){const g=tr[i];if(tintCv.width<d.frameW||tintCv.height<d.frameH){tintCv.width=d.frameW;tintCv.height=d.frameH}tx.globalCompositeOperation='source-over';tx.clearRect(0,0,d.frameW,d.frameH);tx.drawImage(S.img,g.sx,g.sy,d.frameW,d.frameH,0,0,d.frameW,d.frameH);tx.globalCompositeOperation='source-in';tx.fillStyle=tcol;tx.fillRect(0,0,d.frameW,d.frameH);
          x.save();x.globalAlpha=.42-i*.09;x.translate(Math.round(g.x-G.cam),Math.round(GY-g.y));x.scale(g.face*sc,sc);x.drawImage(tintCv,0,0,d.frameW,d.frameH,-d.anchorX,-d.anchorY,d.frameW,d.frameH);x.restore()}
        x.save();x.translate(Math.round(f.x-G.cam)+jit,Math.round(GY-f.y));x.scale(f.face*sc,sc)}
      const aura=f.st==='attack'&&!ex&&(f.mv.sup||(f.ch==='coach'&&f.mv.spec))&&G.f%4<2;   // Super Arts, and the Tutor's specials, glow
      if(aura){solid(f.mv.sup?'#ffe066':'#74c0fc');for(const [ox,oy] of [[-1,0],[1,0],[0,-1],[0,1],[-2,0],[2,0]])x.drawImage(tintCv,0,0,d.frameW,d.frameH,-d.anchorX+ox,-d.anchorY+oy,d.frameW,d.frameH)}
      if(ex||parry){solid(ex?'#ffd43b':'#74c0fc');for(const [ox,oy] of [[-1,0],[1,0],[0,-1],[0,1]])x.drawImage(tintCv,0,0,d.frameW,d.frameH,-d.anchorX+ox,-d.anchorY+oy,d.frameW,d.frameH)}
      if(flash){solid(flash);x.drawImage(tintCv,0,0,d.frameW,d.frameH,-d.anchorX,-d.anchorY,d.frameW,d.frameH)}
      else x.drawImage(S.img,sxp,syp,d.frameW,d.frameH,-d.anchorX,-d.anchorY,d.frameW,d.frameH);x.restore();clothDraw(f,true)}
    else{const tgt=livePose(G,f),snap=f.st==='attack'?.75:f.st==='hit'||f.st==='parry'||f.st==='block'?.7:.4;f.pose=blendPose(f.pose,tgt,G.hitstop>0&&f.pose?0:snap);   // a touch of smoothing so one state flows into the next
      
      drawRig(x,f.c,f.pal,f.pose,f.x-G.cam+jit,GY-f.y,f.face,(f.st==='down'||f.st==='ko')&&f.y<=0?'lie':f.y>0?'air':'ground',flash,f.ch)}
    const s=f.c.body.h;
    if(G.phase==='fight'||G.phase==='intro'){const col=f.id?'#ff6b6b':'#4dabf7',mx=Math.round(clamp(f.x-G.cam,8,W-8)),my=Math.round(Math.max(40,GY-f.y-(104+f.c.body.h*8)*s));x.fillStyle='#14110f';x.beginPath();x.moveTo(mx-5,my-1);x.lineTo(mx+5,my-1);x.lineTo(mx,my+6);x.closePath();x.fill();x.fillStyle=col;x.beginPath();x.moveTo(mx-3.5,my);x.lineTo(mx+3.5,my);x.lineTo(mx,my+4.5);x.closePath();x.fill()}   // blue arrow = player 1, red = player 2
    if(f.st==='attack'&&f.mvLabel&&f.f<46)txt(f.mvLabel.toUpperCase(),clamp(f.x-G.cam,50,W-50),Math.max(44,GY-f.y-112*s),6,f.mv.sup?'#ffe066':'#fff','center');
    if(f.st==='freeze'){for(let i=0;i<3;i++)txt(i===1?'?':'*',f.x-G.cam-9+i*9,GY-f.y-90*s-(G.f/6+i*2)%5,8,'#9fd8ff','center')}
    if(f.st==='dizzy'){for(let i=0;i<3;i++){const a=G.f*.2+i*2.1;x.fillStyle='#ffe066';x.fillRect(Math.round(f.x-G.cam+Math.cos(a)*12),Math.round(GY-f.y-92*s+Math.sin(a)*3),3,3)}}}
  /* ---- the stage: a city rooftop at dusk, in layers that slide at different speeds as the camera moves ----
     far to near: sky and sun (still), clouds (drifting), far skyline, nearer buildings with lit windows and a neon sign,
     the rooftop's back wall and fence with string lights, then the floor, whose rows scroll faster the closer they are. */
  const rs=(()=>{let s=11;return()=>(s=(s*16807)%2147483647)/2147483647})(),mkc=(w,h)=>{const c=document.createElement('canvas');c.width=Math.ceil(w);c.height=h;return c},SPAN=STAGE-W,HZ=GY-12;
  const sky=mkc(W,HZ);{const g=sky.getContext('2d'),gr=g.createLinearGradient(0,0,0,HZ);gr.addColorStop(0,'#171238');gr.addColorStop(.45,'#4a2466');gr.addColorStop(.78,'#c2506a');gr.addColorStop(1,'#f6a35a');g.fillStyle=gr;g.fillRect(0,0,W,HZ);
    for(let i=0;i<46;i++){g.fillStyle='rgba(255,255,255,'+(.25+rs()*.6).toFixed(2)+')';g.fillRect(Math.floor(rs()*W),Math.floor(rs()*70),1,1)}
    for(let r=26;r>0;r-=2){g.fillStyle=r>18?'rgba(255,200,120,.08)':r>12?'#ffcf80':'#ffe9b0';g.beginPath();g.arc(250,HZ-14,r,0,7);g.fill()}
    g.fillStyle='rgba(255,170,120,.5)';for(const [cx,cy,cw] of [[60,96,70],[150,84,50],[300,104,90],[340,78,40]]){g.fillRect(cx,cy,cw,2);g.fillRect(cx+8,cy-2,cw-20,2);g.fillRect(cx+4,cy+2,cw-12,1)}}
  const clouds=[[20,40,54,.05],[170,58,70,.03],[310,30,44,.07]];
  const blinkers=[];   // small lights that switch on and off: [layer speed, x, y, w, h, colour, period, phase]
  const skyline=(k,base,minH,maxH,col,win,detail)=>{const w=W+SPAN*k+4,c=mkc(w,HZ),g=c.getContext('2d');let bx=-6;while(bx<w){const bw=18+Math.floor(rs()*(detail?34:26)),bh=minH+Math.floor(rs()*(maxH-minH)),by=HZ-bh;g.fillStyle=col;g.fillRect(bx,by,bw,bh);
      if(detail){g.fillStyle='rgba(255,255,255,.06)';g.fillRect(bx,by,2,bh);g.fillStyle='rgba(0,0,0,.25)';g.fillRect(bx+bw-3,by,3,bh);
        if(rs()<.4){g.fillStyle=col;g.fillRect(bx+4,by-9,10,9);g.fillRect(bx+3,by-11,12,2);g.fillRect(bx+6,by-3,1,3);g.fillRect(bx+11,by-3,1,3)}                                   // water tank
        else if(rs()<.5){g.fillStyle=col;g.fillRect(bx+bw-8,by-16,1,16);blinkers.push([k,bx+bw-9,by-18,3,2,'#ff4d4d',70+Math.floor(rs()*40),Math.floor(rs()*60)])}}         // mast with a warning light
      for(let wy=by+5;wy<HZ-4;wy+=detail?7:6)for(let wx=bx+3;wx<bx+bw-4;wx+=detail?6:5){const r=rs();if(r<win){g.fillStyle=r<win*.3?'#ffe9a8':'#f2b85a';g.fillRect(wx,wy,detail?3:2,detail?4:3)}else if(detail&&r<win+.03)blinkers.push([k,wx,wy,3,4,'#ffe9a8',160+Math.floor(rs()*200),Math.floor(rs()*300)])}
      bx+=bw+(detail?2+Math.floor(rs()*6):0)}return c};
  const far=skyline(.18,0,26,70,'#3a2358',.16,0),mid=skyline(.45,0,44,112,'#231640',.24,1);
  {const g=mid.getContext('2d'),nx=Math.floor(mid.width*.42),ny=HZ-96;g.fillStyle='#120b26';g.fillRect(nx-3,ny-3,62,17);g.fillRect(nx+8,ny+14,3,10);g.fillRect(nx+46,ny+14,3,10)}   // billboard frame for the neon sign
  const NEON=[Math.floor(mid.width*.42),HZ-96];
  /* rooftop back wall, fence posts and the two end walls that mark the edges of the stage */
  const near=mkc(W+SPAN*.82+4,HZ+2);{const g=near.getContext('2d'),w=near.width;
    g.strokeStyle='rgba(180,170,220,.16)';g.lineWidth=1;for(let i=-60;i<w+60;i+=5){g.beginPath();g.moveTo(i,HZ-18);g.lineTo(i+34,HZ-52);g.stroke();g.beginPath();g.moveTo(i+34,HZ-18);g.lineTo(i,HZ-52);g.stroke()}          // chain-link fence
    g.fillStyle='#16102c';g.fillRect(0,HZ-54,w,2);for(let px=6;px<w;px+=58){g.fillRect(px,HZ-56,3,40);g.fillStyle='#2a2148';g.fillRect(px,HZ-56,1,40);g.fillStyle='#16102c'}
    g.fillStyle='#2b2146';g.fillRect(0,HZ-18,w,20);g.fillStyle='#3a2e5c';g.fillRect(0,HZ-18,w,3);g.fillStyle='#1c1533';for(let bx=0;bx<w;bx+=22){g.fillRect(bx,HZ-15,1,17)}g.fillRect(0,HZ-8,w,1);                                // low brick parapet
    for(const [ax,aw,ah] of [[70,34,20],[w*.5,46,26],[w-120,30,18]]){g.fillStyle='#1a1330';g.fillRect(ax,HZ-18-ah,aw,ah);g.fillStyle='#2e2450';g.fillRect(ax,HZ-18-ah,aw,2);g.fillStyle='#0f0a20';for(let v=3;v<aw-3;v+=4)g.fillRect(ax+v,HZ-18-ah+5,2,ah-9)}   // air-conditioning units
    g.strokeStyle='#0d0919';g.beginPath();for(let px=6;px<w-58;px+=58){g.moveTo(px+1,HZ-55);g.quadraticCurveTo(px+30,HZ-44,px+59,HZ-55)}g.stroke();
    for(let px=6;px<w-58;px+=58)for(let t=1;t<6;t++){const lx=px+1+t*9.6,ly=HZ-55+11*4*(t/6)*(1-t/6);blinkers.push([.82,Math.round(lx)-1,Math.round(ly),2,2,['#ffd27a','#ff8fab','#8ce99a','#74c0fc'][(t+px)%4],0,0])}}                    // string lights (always on, drawn with a glow)
  const ends=mkc(STAGE,HZ+2);{const g=ends.getContext('2d');for(const ex of [0,STAGE-26]){g.fillStyle='#1d1634';g.fillRect(ex,HZ-120,26,122);g.fillStyle='#2c2350';g.fillRect(ex+(ex?0:24),HZ-120,2,122);g.fillStyle='#120d24';for(let by=HZ-116;by<HZ;by+=8)for(let bx=ex+((by>>3)%2?0:6);bx<ex+26;bx+=12)g.fillRect(bx,by,1,7);g.fillStyle='#3d326a';g.fillRect(ex-2,HZ-122,30,3)}}
  /* floor: drawn flat once, then shown one pixel row at a time, nearer rows sliding faster, which gives it depth */
  const FH=H-HZ,floor=mkc(W+SPAN*(1+FH*.022)+8,FH);{const g=floor.getContext('2d'),w=floor.width,gr=g.createLinearGradient(0,0,0,FH);gr.addColorStop(0,'#6a5f86');gr.addColorStop(.25,'#57507a');gr.addColorStop(1,'#2c2848');g.fillStyle=gr;g.fillRect(0,0,w,FH);
    g.fillStyle='rgba(255,220,170,.10)';g.fillRect(0,0,w,2);g.fillStyle='rgba(0,0,0,.22)';for(let r=0,y=3;y<FH;r++,y+=3+r*2)g.fillRect(0,y,w,1);
    for(let sx=0;sx<w;sx+=40){g.fillStyle='rgba(0,0,0,.2)';g.fillRect(sx,0,1,FH);g.fillStyle='rgba(255,255,255,.05)';g.fillRect(sx+1,0,1,FH)}
    for(let i=0;i<120;i++){g.fillStyle='rgba(0,0,0,'+(rs()*.12).toFixed(2)+')';g.fillRect(Math.floor(rs()*w),Math.floor(rs()*FH),2+Math.floor(rs()*5),1)}}
  function drawStage(sx,sy){const cam=G.cam,t=G.f;x.drawImage(sky,sx*.2,sy*.2);
    x.fillStyle='rgba(255,190,150,.35)';for(const c of clouds){const cx=((c[0]+t*c[3])%(W+120))-60;x.fillRect(Math.round(cx),c[1],c[2],3);x.fillRect(Math.round(cx)+8,c[1]-3,c[2]-22,3);x.fillRect(Math.round(cx)+14,c[1]+3,c[2]-30,2)}
    x.drawImage(far,Math.round(-cam*.18+sx*.4),Math.round(sy*.4));x.fillStyle='rgba(246,163,90,.10)';x.fillRect(0,HZ-60,W,60);
    x.drawImage(mid,Math.round(-cam*.45+sx*.6),Math.round(sy*.6));
    {const nx=Math.round(NEON[0]-cam*.45),ny=NEON[1],on=t%240<200||t%14<7;x.fillStyle=on?'#ff5fa2':'#5a2444';x.font='bold 9px monospace';x.textAlign='left';if(on){x.fillStyle='rgba(255,95,162,.25)';x.fillRect(nx-5,ny-5,66,21)}x.fillStyle=on?'#ffd0e4':'#5a2444';x.fillText('ROUND 2',nx+3,ny+9)}
    x.drawImage(near,Math.round(-cam*.82+sx*.9),Math.round(sy*.9));x.drawImage(ends,Math.round(-cam+sx),Math.round(sy));
    for(const b of blinkers){if(b[6]&&((t+b[7])%b[6])>b[6]*.55)continue;const bx=Math.round(b[1]-cam*b[0]);if(bx<-4||bx>W+4)continue;if(!b[6]){x.fillStyle='rgba(255,220,160,.22)';x.fillRect(bx-1,b[2]-1,b[3]+2,b[4]+2)}x.fillStyle=b[5];x.fillRect(bx,b[2],b[3],b[4])}
    for(let r=0;r<FH;r++)x.drawImage(floor,Math.round(cam*(1+r*.022)),r,W,1,Math.round(sx),HZ+r+Math.round(sy),W,1)}
  const txt=(s,px,py,sz,col,al)=>{x.font='bold '+sz+'px monospace';x.textAlign=al||'left';x.fillStyle='#14110f';x.fillText(s,px+1,py+1);x.fillStyle=col;x.fillText(s,px,py)};
  /* ---- heads-up display: real page elements laid over the game picture, so text stays sharp at any size ---- */
  const hudEl=root.querySelector('.fg-hud'),HU=[];
  hudEl.innerHTML=[0,1].map(i=>'<div class="fg-h fg-h'+i+'"><img class="fg-face" alt=""><div class="fg-hb"><div class="fg-hrow"><b class="fg-name"></b><span class="fg-pips"><i></i><i></i></span></div><div class="fg-life"><i class="fg-red"></i><i class="fg-hp"></i></div><div class="fg-sub"><span class="fg-lab">STUN</span><div class="fg-bar fg-stun"><i></i></div><span class="fg-lab">GUARD</span><div class="fg-bar fg-guard"><i></i></div></div><div class="fg-call"></div></div></div>').join('')+
    '<div class="fg-timer"></div><div class="fg-big"></div><div class="fg-moves"></div>'+[0,1].map(i=>'<div class="fg-m fg-m'+i+'"><div class="fg-mrow"><b class="fg-stock"></b><span class="fg-sa"></span><span class="fg-tag"></span></div><div class="fg-meter"></div></div>').join('');
  [0,1].forEach(i=>{const h=hudEl.querySelector('.fg-h'+i),m=hudEl.querySelector('.fg-m'+i),q=(e,c)=>e.querySelector(c);HU[i]={face:q(h,'.fg-face'),name:q(h,'.fg-name'),pips:[...h.querySelectorAll('.fg-pips i')],red:q(h,'.fg-red'),hp:q(h,'.fg-hp'),stun:q(h,'.fg-stun i'),guard:q(h,'.fg-guard i'),call:q(h,'.fg-call'),stock:q(m,'.fg-stock'),sa:q(m,'.fg-sa'),tag:q(m,'.fg-tag'),meter:q(m,'.fg-meter'),c:{}}});
  const hTimer=hudEl.querySelector('.fg-timer'),hBig=hudEl.querySelector('.fg-big'),hMoves=hudEl.querySelector('.fg-moves'),HC={};hTimer.style.pointerEvents='auto';hTimer.style.cursor='pointer';hTimer.title='Pause and show the command list';hTimer.addEventListener('pointerdown',e=>{e.preventDefault();paused=!paused});
  const MOTXT={qcf:'↓↘→',qcb:'↓↙←',dp:'→↓↘',hcb:'→↘↓↙←',hcf:'←↙↓↘→',r360:'full circle',cbf:'hold ← then →',cdu:'hold ↓ then ↑'},BTXT={LP:'light punch',MP:'medium punch',HP:'heavy punch',LK:'light kick',MK:'medium kick',HK:'heavy kick'};
  /* the command list, shown while paused (directions are written for a fighter facing right) */
  function moveList(f){const c=f.c,row=(a,b)=>'<div><b>'+a+'</b><span>'+b+'</span></div>',esc=t=>String(t).replace(/[&<>]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;'})[m]);
    return'<h4>'+esc(c.name)+' · command list</h4>'+c.inputs.map(m=>row(esc(c.names[m[0]]),MOTXT[m[1]]+' + '+(m[2]==='P'?'punch':'kick'))).join('')+(c.airSpin?row('Air '+esc(c.names.qcbK),'↓↙← + kick in the air'):'')+
      c.cmd.map(m=>row(esc(m.name),({f:'→',b:'←',d:'↓ in the air'})[m.dir]+' + '+BTXT[m.btn]+(m.mv.lvl==='o'?' (overhead)':''))).join('')+c.tcs.map(t=>row('Target combo',t.map(n=>BTXT[n.slice(1)]).join(', then '))).join('')+
      row(esc(f.sa.name)+' (Super Art)',(f.sa.kind==='buster'?'two full circles':'↓↘→ ↓↘→')+' + punch, full bar')+row('EX special','the same motion with two punches or two kicks ('+EX_COST+' meter)')+
      row('Throw / back throw','light P+K · hold ← + light P+K to throw them behind you')+row('Leap attack / taunt','medium P+K · heavy P+K')+row('Parry','tap → (or ↓ for lows) as the hit lands')+row('Dash / high jump / quick rise','tap →→ or ←← · ↓ then ↑ · tap ↓ as you land')+row('Juggle','hit a launched opponent again before they land, up to '+JUGGLE_MAX+' times')+(f.ch==='coach'?row('Tackle chain','after a tackle lands, hold ← briefly then → + kick again'):'')+(f.ch==='jab'?row('Double Shift follow-ups','after it hits: kick (overhead) or ↓ + kick (sweep)'):'')+(f.sa.hold?row('Charge the Super','keep punch held to reach level 2 and 3; level 3 cannot be blocked'):'')}
  const put=(cache,k,v,fn)=>{if(cache[k]!==v){cache[k]=v;fn(v)}};
  /* announcer: the browser's own speech voice calls the round, the fight and the K.O. */
  const say=t=>{try{const sy=window.speechSynthesis;if(!sy)return;const u=new SpeechSynthesisUtterance(t);u.rate=1.15;u.pitch=.7;u.volume=.8;sy.cancel();sy.speak(u)}catch(e){}};
  function hud(){G.p.forEach((f,i)=>{const h=HU[i],c=h.c,who=two?'P'+(i+1):AI[i]?'CPU':i?'DUMMY':'YOU';
      put(c,'ch',f.ch+f.sa.name,()=>{const hs=(ASSETS.busts&&ASSETS.busts[f.ch])||(ASSETS.heads&&ASSETS.heads[f.ch]);if(hs){h.face.src=sheetURL(hs);h.face.hidden=false}else h.face.hidden=true;h.sa.innerHTML='<span class="fg-num">'+(['I','II','III'][f.saI]||'I')+'</span> '+String(f.sa.name).replace(/[&<>]/g,'');h.meter.innerHTML=Array.from({length:f.sa.stocks},()=>'<div><i></i></div>').join('');h.segs=[...h.meter.querySelectorAll('i')]});
      put(c,'name',f.c.name+'|'+who,()=>{h.name.textContent=f.c.name;h.name.dataset.who=who});
      put(c,'hp',Math.round(f.hp/f.c.hp*1000),v=>{h.hp.style.width=v/10+'%';h.hp.classList.toggle('low',v<250)});put(c,'red',Math.round(f.red/f.c.hp*1000),v=>{h.red.style.width=v/10+'%'});
      const sf=f.st==='dizzy'?1:f.stun/f.c.stunMax;put(c,'stun',Math.round(sf*100),v=>{h.stun.style.width=v+'%';h.stun.parentNode.classList.toggle('hot',v>75)});
      put(c,'guard',Math.round(f.guard/GUARD_MAX*100),v=>{h.guard.style.width=v+'%';h.guard.parentNode.classList.toggle('hot',v<30)});
      put(c,'wins',f.wins,v=>h.pips.forEach((e,k)=>e.classList.toggle('on',k<v)));
      const stocks=Math.floor(f.meter/f.sa.bar),full=f.meter>=f.sa.bar;put(c,'stock',stocks,v=>{h.stock.textContent=v;h.stock.classList.toggle('has',v>0)});
      put(c,'tag',(full?'SUPER READY':f.meter>=EX_COST?'EX':'')+(f.buff?' · FIRED UP':'')+(f.hp<=f.c.hp*.25?' · CRAM MODE':''),v=>{h.tag.textContent=v;h.tag.classList.toggle('go',full)});
      if(h.segs)h.segs.forEach((e,k)=>{const v=Math.round(clamp((f.meter-k*f.sa.bar)/f.sa.bar,0,1)*100);if(e._v!==v){e._v=v;e.style.width=v+'%';e.parentNode.classList.toggle('full',v>=100)}});
      /* what just happened to this fighter's opponent: combo count and damage, or a parry / counter call-out */
      const o=G.p[1-i],m=G.msg&&G.msg.id===i&&G.msg.f>=0&&G.msg.t!=='K.O.'&&G.msg.t!=='TIME'?G.msg.t:'';const txtc=o.combo>1&&o.comboT>0?o.combo+' HIT COMBO · '+Math.round(o.cdmg||0):m;put(c,'call',txtc,v=>{h.call.textContent=v;h.call.className='fg-call'+(v?' on':'')+(/PARRY/.test(v)?' blue':/BREAK/.test(v)?' red':/FIRED/.test(v)?' green':'')})});
    put(HC,'t',cfg.training?'∞':String(Math.max(0,Math.ceil(G.timer/60))).padStart(2,'0'),v=>{hTimer.textContent=v;hTimer.classList.toggle('low',+v<=10)});
    const big=G.phase==='intro'?(G.pf<50?'ROUND '+G.round:'FIGHT!'):G.msg&&G.msg.f>=0&&(G.msg.t==='K.O.'||G.msg.t==='TIME')?G.msg.t:'';put(HC,'mv',paused?G.p[0].ch+'|'+G.p[0].sa.name:'',v=>{hMoves.innerHTML=v?moveList(G.p[0])+(two?moveList(G.p[1]):''):'';hMoves.classList.toggle('on',!!v)});
    put(HC,'big',big,v=>{if(v&&!cfg.mute)say(v==='K.O.'?'K O':v.replace('!',''));hBig.textContent=v;hBig.className='fg-big'+(v?' on':'')+(v==='FIGHT!'?' gold':'')})}
  function draw(){const sh=G.shake>0?[(Math.random()-.5)*G.shake,(Math.random()-.5)*G.shake]:[0,0];x.setTransform(RES,0,0,RES,0,0);x.imageSmoothingEnabled=false;drawStage(sh[0],sh[1]);x.save();x.translate(Math.round(sh[0]),Math.round(sh[1]));
    if(G.freeze>0){x.fillStyle='rgba(8,8,30,.72)';x.fillRect(0,0,W,H);const f=G.p[G.freezeBy];x.strokeStyle='#ffe066';x.lineWidth=1;for(let i=0;i<14;i++){const a=i/14*6.283+G.f*.1;x.beginPath();x.moveTo(f.x-G.cam+Math.cos(a)*20,GY-50+Math.sin(a)*20);x.lineTo(f.x-G.cam+Math.cos(a)*(60+G.freeze*3),GY-50+Math.sin(a)*(60+G.freeze*3));x.stroke()}}
    for(const f of G.p){const k=(1-Math.min(.55,f.y/150))*(f.st==='crouch'||f.crB||(f.mv&&f.mv.cr&&f.st==='attack')?1.25:f.st==='dashF'||f.st==='dashB'?1.35:1),rw=Math.round(15*f.c.body.w*k),cx=Math.round(f.x-G.cam);x.fillStyle='rgba(8,6,24,.45)';if(sheet2Of(f)){x.beginPath();x.ellipse(cx,GY+2.5,rw*1.25,3.6,0,0,6.3);x.fill();x.fillStyle='rgba(8,6,24,.3)';x.beginPath();x.ellipse(cx,GY+2.5,rw*.8,2.2,0,0,6.3);x.fill();continue}x.fillRect(cx-rw,GY+1,rw*2,3);x.fillRect(cx-rw+3,GY,rw*2-6,1);x.fillRect(cx-rw+3,GY+4,rw*2-6,1)}
    const order=G.p[0].st==='attack'?[1,0]:[0,1];for(const i of order)drawFighter(G.p[i]);
    for(const pr of G.proj){const px=pr.x-G.cam,py=GY-pr.y,r=pr.big?13:7;if(pr.aegis){const X=Math.round(px),a=pr.life-pr.f<24?(pr.life-pr.f)/24:Math.min(1,pr.f/8);x.globalAlpha=a;x.fillStyle='#6b4a2a';x.fillRect(X-8,GY-88,16,86);x.fillStyle=pr.cool>8?'#fff':'#eef4ff';x.fillRect(X-6,GY-86,12,82);x.fillStyle='#2f4fd0';for(let i=0;i<9;i++)x.fillRect(X-4,GY-82+i*9+((pr.f>>2)+i)%3,4+((i*5+(pr.f>>3))%5),1);x.fillStyle='#e5484d';x.fillRect(X-4,GY-12,8,1);x.fillStyle='rgba(159,216,255,.35)';x.fillRect(X-11,GY-90,22,90);x.globalAlpha=1;continue}if(!pr.sup){const d=sign(pr.vx),X=Math.round(px),Y=Math.round(py),t=pr.f,big=pr.ex?2:0,disc=(cx,cy,r,col)=>{x.fillStyle=col;x.beginPath();x.arc(cx,cy,r,0,7);x.fill()};
        /* every fighter throws a different projectile */
        if(pr.kind==='jab'){for(let i=3;i>0;i--)disc(X-d*i*5,Y+((t+i)%3-1),4+big-i*.6,'rgba(255,120,40,'+(.5-i*.12)+')');disc(X,Y,6+big,'#14110f');disc(X,Y,5+big,'#ff7a1a');disc(X+d,Y,3.2+big*.6,'#ffd43b');disc(X+d*2,Y,1.5,'#fff');   // Speed: a fireball with a flame tail
          x.fillStyle='#ffb347';for(let i=0;i<3;i++)x.fillRect(X-d*(6+i*3),Y-4+((t*3+i*5)%9),2,2)}
        else if(pr.kind==='coach'){const R=6+big;disc(X,Y,R+3,'rgba(116,192,252,.28)');disc(X,Y,R+1,'#14110f');disc(X,Y,R,'#ffe066');disc(X,Y,R-2.5,'#fff9db');   // Tutor: a crackling electric sphere
          x.strokeStyle='#a5d8ff';x.lineWidth=1;for(let i=0;i<4;i++){const a=((t>>1)*2.4+i*1.57)%6.283,r1=R+1,r2=R+6+((t+i*3)%4);x.beginPath();x.moveTo(X+Math.cos(a)*r1,Y+Math.sin(a)*r1);x.lineTo(X+Math.cos(a+.5)*(r1+r2)/2,Y+Math.sin(a+.5)*(r1+r2)/2);x.lineTo(X+Math.cos(a-.2)*r2,Y+Math.sin(a-.2)*r2);x.stroke()}
          x.strokeStyle='#1c7ed6';x.beginPath();x.arc(X,Y,R-1,(t*.4)%6.283,(t*.4)%6.283+1.6);x.stroke()}
        else{for(let i=3;i>0;i--)disc(X-d*i*5,Y,5+big-i,'rgba(77,171,247,'+(.42-i*.1)+')');disc(X,Y,7+big,'#14110f');disc(X,Y,6+big,'#4dabf7');disc(X+d,Y,4+big*.6,'#a5d8ff');disc(X+d*2,Y,2,'#fff');   // Boss: a blue energy ball
          x.strokeStyle='#d0ebff';x.lineWidth=1;x.beginPath();x.arc(X,Y,8+big+(t%4>1?1:0),-1.2*d+(d<0?3.14:0),1.2*d+(d<0?3.14:0),d<0);x.stroke()}
        continue}x.fillStyle=pr.sup?'#ffe066':'#7cc4ff';x.beginPath();x.arc(px,py,r+Math.sin(pr.f*.9)*1.5,0,7);x.fill();x.fillStyle='#fff';x.beginPath();x.arc(px+sign(pr.vx)*2,py,r*.5,0,7);x.fill();x.fillStyle=pr.sup?'rgba(255,224,102,.4)':'rgba(124,196,255,.4)';for(let i=1;i<4;i++)x.fillRect(px-sign(pr.vx)*i*6-2,py-r+i*2,4,(r-i*2)*2)}
    for(const e of G.fx){const px=e.x-G.cam,py=e.y,t=e.f;if(e.t==='hit'||e.t==='heavy'){const n=e.t==='heavy'?10:7,r=(e.t==='heavy'?5:3)+t*2.4;x.strokeStyle=t<4?'#fff':e.t==='heavy'?'#ff8a00':'#ffe066';x.lineWidth=e.t==='heavy'?2:1;for(let i=0;i<n;i++){const a=i/n*6.283+e.x;x.beginPath();x.moveTo(px+Math.cos(a)*r*.4,py+Math.sin(a)*r*.4);x.lineTo(px+Math.cos(a)*r,py+Math.sin(a)*r);x.stroke()}}
      else if(e.t==='block'){x.strokeStyle='#9fd0ff';x.lineWidth=1;x.beginPath();x.arc(px,py,3+t*1.4,0,7);x.stroke()}
      else if(e.t==='parry'||e.t==='rparry'){x.strokeStyle=e.t==='rparry'?'#ff5a5a':'#e8f6ff';x.lineWidth=2;x.beginPath();x.arc(px,py,4+t*3,0,7);x.stroke();x.lineWidth=1;for(let i=0;i<8;i++){const a=i/8*6.283;x.beginPath();x.moveTo(px+Math.cos(a)*(6+t*2),py+Math.sin(a)*(6+t*2));x.lineTo(px+Math.cos(a)*(12+t*4),py+Math.sin(a)*(12+t*4));x.stroke()}}}
    for(const q of parts){const px=Math.round(q.x-G.cam),py=Math.round(q.y),big=q.life>14;x.fillStyle=q.col;x.fillRect(px,py,big?2:1,big?2:1);if(big){x.fillStyle='#fff';x.fillRect(px,py,1,1)}}   // sparks: gold on hit, blue on block and parry
    if(cfg.hitboxes){for(const f of G.p){const hb=hurtbox(f);x.strokeStyle='rgba(80,200,255,.9)';x.fillStyle='rgba(80,200,255,.18)';x.fillRect(hb[0]-G.cam,GY-hb[1]-hb[3],hb[2],hb[3]);x.strokeRect(hb[0]-G.cam+.5,GY-hb[1]-hb[3]+.5,hb[2],hb[3]);if(f.st==='attack'&&f.f>f.mv.su&&f.f<=f.mv.su+f.mv.ac&&!f.mv.proj){const a=hitbox(f);x.fillStyle='rgba(255,60,60,.3)';x.strokeStyle='rgba(255,60,60,.95)';x.fillRect(a[0]-G.cam,GY-a[1]-a[3],a[2],a[3]);x.strokeRect(a[0]-G.cam+.5,GY-a[1]-a[3]+.5,a[2],a[3])}}}
    x.restore();if(G.flash>0){x.fillStyle=G.flashC;x.globalAlpha=G.flash/8;x.fillRect(0,0,W,H);x.globalAlpha=1}
    hud();
    if(paused){x.fillStyle='rgba(0,0,0,.6)';x.fillRect(0,0,W,H);txt('PAUSED · Esc or tap the clock to resume',W/2,36,7,'#fff','center')}
    if(cfg.training&&cfg.showInput){inputLog.slice(0,10).forEach((b,i)=>{const s=(b&U?'↑':'')+(b&D?'↓':'')+(b&L?'←':'')+(b&R?'→':'')+' '+(b&LP?'LP ':'')+(b&MP?'MP ':'')+(b&HP?'HP ':'')+(b&LK?'LK ':'')+(b&MK?'MK ':'')+(b&HK?'HK':'');txt(s,6,48+i*9,7,i?'#9ab':'#fff')})}
    if(cfg.training&&cfg.frameData){const a=G.p[0];const mv=a.mv||a.lastMv;if(a.mv)a.lastMv=a.mv,a.lastName=a.mvName;if(mv){const adv=a.adv&&a.adv.stun!=null?(a.adv.stun-(mv.re+Math.max(0,mv.ac-1))):null;txt((a.lastName||'')+'  startup '+(mv.su+1)+'  active '+mv.ac+'  recovery '+mv.re,W/2,H-28,7,'#fff','center');if(a.adv)txt(a.adv.hit==='parried'?'PARRIED':('on '+a.adv.hit+': '+(adv>=0?'+':'')+adv),W/2,H-20,7,adv>=0?'#7ee0a8':'#ff8a8a','center')}}}
  function loop(ts){raf=0;if(!alive)return;if(!root.isConnected){destroy();return}if(document.hidden||!root.offsetParent){last=0;raf=requestAnimationFrame(loop);return}
    if(!last)last=ts;acc+=Math.min(100,ts-last);last=ts;let n=0;while(acc>=1000/FPS&&n<5){if(!paused)frame();acc-=1000/FPS;n++}if(n===5)acc=0;draw();raf=requestAnimationFrame(loop)}
  function destroy(){alive=false;cancelAnimationFrame(raf);removeEventListener('keydown',kd);removeEventListener('keyup',ku);removeEventListener('blur',blur);try{ac&&ac.close()}catch(e){}host.innerHTML=''}
  raf=requestAnimationFrame(loop);
  return{destroy,G,setCfg:(o)=>Object.assign(cfg,o),pause:v=>{paused=v}}}

/* headless run for tests: two AIs, no drawing */
function simulate(o){const cfg={p1:{ch:o.a||'ace',sa:o.sa1||0,pal:0},p2:{ch:o.b||'jab',sa:o.sa2||0,pal:0},training:!!o.training,infMeter:!!o.infMeter};const G=newGame(cfg),A=[makeAI(o.la||5),makeAI(o.lb||5)];const ev={parry:0,block:0,hit:0,super:0,ko:0,tech:0,frames:0,dizzy:0,maxCombo:0,proj:0,throws:0};
  for(let i=0;i<(o.frames||6000)&&!G.over;i++){const i1=o.in1?o.in1(G,i):aiInput(G,A[0],G.p[0],G.p[1]),i2=o.in2?o.in2(G,i):aiInput(G,A[1],G.p[1],G.p[0]);step(G,[i1,i2]);for(const s of G.snd){if(s==='parry')ev.parry++;if(s==='block')ev.block++;if(s==='hit'||s==='heavy')ev.hit++;if(s==='super')ev.super++;if(s==='ko')ev.ko++;if(s==='dizzy')ev.dizzy++;if(s==='whoosh')ev.proj++;if(s==='grab')ev.throws++}
    for(const f of G.p){ev.maxCombo=Math.max(ev.maxCombo,f.combo);if(!isFinite(f.x)||!isFinite(f.y)||!isFinite(f.hp))throw new Error('NaN in fighter state at frame '+i)}ev.frames=i+1}
  return{ev,over:G.over,G}}
const API={keySheet,load2D,pose2D,RES,sheetURL,mount,simulate,ready,cellPose,AIR_CELLS,POSE,CHARS,newGame,step,ASSETS,SPRITE_ROWS,SPRITE_ANIMS,exportSheet,downloadSheet,U,D,L,R,LP,MP,HP,LK,MK,HK,W,H};
if(typeof window!=='undefined')window.PMFight=API;if(typeof module!=='undefined')module.exports=API;
})();
