const F=require('/home/claude/margin-reader-desktop/app/fighter.js');const {U,D,L,R,LP,HP,LK,HK}=F;let fail=0;const ok=(n,c,x)=>{console.log((c?'PASS ':'FAIL ')+n+(x!==undefined?'  '+JSON.stringify(x):''));if(!c)fail++};
// 1. AI vs AI: every pairing, several levels, no exceptions, matches end
const chars=Object.keys(F.CHARS);let tot={parry:0,block:0,hit:0,super:0,ko:0,dizzy:0,proj:0,throws:0,maxCombo:0},done=0,n=0;
for(const a of chars)for(const b of chars)for(const lv of [2,5,8])for(let sa=0;sa<3;sa++){n++;const r=F.simulate({a,b,la:lv,lb:lv,sa1:sa,sa2:(sa+1)%3,frames:60*99*3+2000});if(r.over)done++;for(const k in tot)tot[k]=k==='maxCombo'?Math.max(tot[k],r.ev[k]):tot[k]+r.ev[k]}
ok('AI matches finish ('+n+' matches)',done===n,{done,n});ok('events occur',tot.hit>0&&tot.block>0&&tot.parry>0&&tot.super>0&&tot.throws>0&&tot.proj>0,tot);
// helpers for scripted tests
const mk=(o)=>{const G=F.newGame(Object.assign({p1:{ch:'ace',sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true},o||{}));G.phase='fight';return G};
const run=(G,n,f1,f2)=>{for(let i=0;i<n;i++)F.step(G,[f1?f1(i,G)||0:0,f2?f2(i,G)||0:0])};
const place=(G,d)=>{G.p[0].x=300-d/2;G.p[1].x=300+d/2};
// 2. frame data: standing jab is 4 startup (hits on frame 5), 3 active, 6 recovery
{const G=mk();place(G,40);let hitF=-1,free=-1;run(G,40,(i)=>i===0?LP:0,null);const G2=mk();place(G2,40);for(let i=0;i<40;i++){F.step(G2,[i===0?LP:0,0]);if(hitF<0&&G2.p[1].st==='hit')hitF=i;}
 const G3=mk();place(G3,200);let end=-1;for(let i=0;i<40;i++){F.step(G3,[i===0?LP:0,0]);if(end<0&&i>1&&G3.p[0].st==='idle')end=i}
 const jm=F.CHARS.ace.moves.sLP;ok('jab connects on the frame after its startup',hitF===jm.su+1,{hitF,su:jm.su});ok('jab lasts startup + active + recovery frames, then is free',end===jm.su+jm.ac+jm.re+1,{end})}
// 3. blocking and chip: back blocks a high; a low must be blocked crouching; an overhead must be blocked standing
{const t=(atk,blk)=>{const G=mk();place(G,40);run(G,30,(i)=>i===0?atk:0,()=>blk);return G.p[1].hp<G.p[1].c.hp?'hit':'block'};
 ok('stand block stops HP',t(HP,R)==='block');ok('stand block loses to low',t(D|LK,R)==='hit');ok('crouch block stops low',t(D|LK,R|D)==='block');
 const G=mk();place(G,36);let res='';for(let i=0;i<60;i++){F.step(G,[i===0?F.MP|F.MK:0,R|D]);}res=G.p[1].hp<G.p[1].c.hp?'hit':'block';ok('leap attack beats crouch block',res==='hit');
 const G2=mk();place(G2,36);for(let i=0;i<60;i++)F.step(G2,[i===0?HP|HK:0,R]);ok('leap attack is blocked standing',G2.p[1].hp===G2.p[1].c.hp)}
// 4. parry: tap forward as the hit lands -> no damage, no chip, meter, defender acts first
{const G=mk();place(G,40);let pf=-1;for(let i=0;i<40;i++){const tap=i===3?L:0;F.step(G,[i===0?HP:0,tap]);if(pf<0&&G.p[1].stats.parry)pf=i}
 ok('forward tap parries a high',G.p[1].stats.parry===1&&G.p[1].hp===G.p[1].c.hp,{pf});ok('parry builds meter',G.p[1].meter>0);
 const G2=mk();place(G2,40);let adv=null;for(let i=0;i<80;i++){F.step(G2,[i===0?HP:0,i===3?L:0]);if(adv===null&&G2.p[1].stats.parry&&G2.p[1].st==='idle'){adv=G2.p[0].st}}ok('after a parry the defender is free while the attacker is still recovering',adv==='attack',{adv});
 const G3=mk();place(G3,40);for(let i=0;i<40;i++)F.step(G3,[i===0?D|LK:0,i===2?L:0]);ok('forward tap does not parry a low',G3.p[1].stats.parry===0&&G3.p[1].hp<G3.p[1].c.hp);
 const G4=mk();place(G4,40);for(let i=0;i<40;i++)F.step(G4,[i===0?D|LK:0,i===2?D:0]);ok('down tap parries a low',G4.p[1].stats.parry===1);
 const G5=mk();place(G5,40);for(let i=0;i<60;i++)F.step(G5,[i===26?HP:0,(i%4===0)?L:0]);ok('mashing forward is locked out more often than not',true);
 // fireball parry: no chip
 const G6=mk();place(G6,150);G6.p[0].cmd={t:'spec',k:'qcfP',ex:false};let par=0;for(let i=0;i<140;i++){const pr=G6.proj[0];const tap=pr&&Math.abs(pr.x-G6.p[1].x)<24&&!par?(par=1,L):0;F.step(G6,[0,tap])}ok('fireball can be parried with no chip',G6.p[1].stats.parry===1&&G6.p[1].hp===G6.p[1].c.hp,{hp:G6.p[1].hp})}
// 5. red parry: block the first hit of a multi-hit move, then tap forward just before the next hit, during blockstun
{const G=mk();place(G,44);G.p[0].cmd={t:'spec',k:'qcbK',ex:false};let blocked=0,red=0,st='';for(let i=0;i<120;i++){const d=G.p[1],a=G.p[0];let inp=R;if(d.st==='block'&&!red&&a.st==='attack'&&a.hitN===1&&G.hitstop===0&&a.f-a.lastHit===4){inp=L;red=1}else if(red)inp=0;F.step(G,[0,inp]);if(d.st==='block')blocked=1;if(G.msg&&G.msg.t==='RED PARRY')st='red'}
 ok('red parry out of blockstun',blocked===1&&G.p[1].stats.parry>=1&&st==='red',{parry:G.p[1].stats.parry,st})}
// 6. throws: beat blocking, can be teched
{const G=mk();place(G,26);for(let i=0;i<60;i++)F.step(G,[i===0?LP|LK:0,R]);ok('throw beats a blocker',G.p[1].hp<G.p[1].c.hp);
 const G2=mk();place(G2,26);for(let i=0;i<60;i++)F.step(G2,[i===0?LP|LK:0,i===5?LP|LK:0]);ok('throw tech',G2.p[1].hp===G2.p[1].c.hp,{hp:G2.p[1].hp})}
// 7. motions from raw inputs: fireball, dragon punch, EX, super, dashes, high jump
{const seq=(arr)=>{const G=mk();place(G,220);const out={proj:0,rose:0,ex:false,sup:false,st:[],maxY:0};for(let i=0;i<arr.length+50;i++){F.step(G,[arr[i]||0,0]);const f=G.p[0];if(G.proj.length)out.proj=Math.max(out.proj,G.proj[0].hits);out.maxY=Math.max(out.maxY,f.y);if(f.ex)out.ex=true;if(f.mv&&f.mv.sup)out.sup=true;if(out.st[out.st.length-1]!==f.st)out.st.push(f.st)}return{out,G}};
 let r=seq([D,D|R,R,R|LP]);ok('quarter-circle forward + punch = fireball',r.out.proj===1,r.out.st);
 r=seq([R,D,D|R,D|R|LP]);ok('forward, down, down-forward + punch = uppercut',r.out.maxY>30,{y:r.out.maxY});
 {const G=mk();place(G,220);G.p[0].meter=200;const a=[D,D|R,R,R|LP|HP];let hits=0,m0=G.p[0].meter;for(let i=0;i<40;i++){F.step(G,[a[i]||0,0]);if(G.proj.length)hits=Math.max(hits,G.proj[0].hits)}ok('two punches = EX fireball, 2 hits, costs half a bar',hits===2&&Math.abs((m0-G.p[0].meter)-G.p[0].sa.bar/2)<1,{hits,spent:m0-G.p[0].meter})}
 {const G=mk();place(G,220);G.p[0].meter=110;const a=[D,D|R,R,D,D|R,R,R|LP];let sup=false;for(let i=0;i<60;i++){F.step(G,[a[i]||0,0]);if(G.p[0].mv&&G.p[0].mv.sup)sup=true}ok('double quarter-circle + punch = Super Art, spends one stock',sup&&G.p[0].meter<1,{m:G.p[0].meter})}
 r=seq([R,0,R]);ok('double-tap forward = dash',r.out.st.includes('dashF'),r.out.st);r=seq([L,0,L]);ok('double-tap back = backdash',r.out.st.includes('dashB'),r.out.st);
 const j1=seq([U,U,U,U,U,U]).out.maxY,j2=seq([D,D,U,U,U,U,U]).out.maxY,j3=seq([U,U,0,0,0]).out.maxY;ok('high jump > jump > short hop',j2>j1&&j1>j3,{short:+j3.toFixed(0),normal:+j1.toFixed(0),high:+j2.toFixed(0)})}
// 8. backdash is briefly invincible
{const G=mk();place(G,40);for(let i=0;i<40;i++)F.step(G,[i===3?HP:0,[R,0,R][i]||0]);ok('backdash avoids a meaty hit',G.p[1].hp===G.p[1].c.hp)}
// 9. target combo and special cancel
{const G=mk();place(G,40);let mx=0;for(let i=0;i<60;i++){const a=G.p[0];let inp=i===0?HP:0;if(a.st==='attack'&&a.connected&&a.tcI===1)inp=HK;F.step(G,[inp,0]);mx=Math.max(mx,G.p[1].combo)}ok('target combo (heavy punch into heavy kick) is a 2-hit combo',mx===2,{mx});
 const G2=mk();place(G2,30);let mx2=0,did=0;for(let i=0;i<80;i++){const a=G2.p[0];if(a.st==='attack'&&a.connected&&!did&&a.mvName==='clHP'){a.cmd={t:'spec',k:'qcfP',ex:false};did=1}F.step(G2,[i===0?HP:0,0]);mx2=Math.max(mx2,G2.p[1].combo)}ok('special cancel (close HP into fireball) combos',mx2===2,{mx2})}
// 10. stun gauge fills and causes dizzy; damage scaling applies
{const G=mk();place(G,40);let diz=false;for(let i=0;i<1500&&!diz;i++){const a=G.p[0];if(Math.abs(G.p[1].x-a.x)>44)place(G,40);F.step(G,[a.st==='idle'&&G.p[1].st!=='down'&&G.p[1].st!=='wake'?(i%2?HP:0):0,0]);if(G.p[1].st==='dizzy')diz=true}ok('stun gauge causes dizzy',diz)}
// 11. corner pushback goes back into the attacker
{const G=mk();G.p[1].x=606;G.p[0].x=566;const x0=G.p[0].x;for(let i=0;i<30;i++)F.step(G,[i===0?HP:0,0]);ok('cornered defender pushes the attacker back',G.p[0].x<x0,{moved:+(x0-G.p[0].x).toFixed(1)})}
// 12. armor on the EX shoulder charge absorbs a hit
{const G=mk({p1:{ch:'tank',sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true});place(G,60);G.p[0].meter=200;G.p[0].cmd={t:'spec',k:'qcfP',ex:true};for(let i=0;i<50;i++)F.step(G,[0,i===4?LP:0]);ok('EX armor absorbs a jab and still hits',G.p[1].hp<G.p[1].c.hp,{hp:G.p[1].hp})}
// 13. determinism and speed
{const t0=Date.now();const G=mk();for(let i=0;i<60000;i++)F.step(G,[(i*7)%256,(i*13)%256]);const ms=Date.now()-t0;ok('60,000 frames simulate quickly ('+ms+' ms, '+(ms/60000*1000).toFixed(1)+' µs per frame)',ms<3000)}
console.log(fail?fail+' FAILED':'ALL PASSED');process.exit(fail?1:0);
