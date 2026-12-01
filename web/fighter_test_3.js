const F=require('/home/claude/margin-reader-desktop/app/fighter.js');const {U,D,L,R,LP,HP,LK,HK,MP,MK}=F;let ok=true;const chk=(n,c,x)=>{console.log((c?'PASS ':'FAIL ')+n,JSON.stringify(x));if(!c)ok=false};
const mk=(a,b)=>{const G=F.newGame({p1:{ch:a||'ace',sa:0,pal:0},p2:{ch:b||'tank',sa:0,pal:0},training:true});G.phase='fight';return G};
const jmp=d=>{const G=mk();G.p[0].x=200;G.p[1].x=500;let m=null;for(let i=0;i<30;i++){F.step(G,[i<3?U|d:i===16?HP:0,0]);if(G.p[0].st==='attack')m=G.p[0].mv}return m};
const na=jmp(0),nb=jmp(R);chk('neutral jump HP differs from forward jump HP',na&&nb&&(na.dmg!==nb.dmg||na.su!==nb.su||na.ac!==nb.ac||na.pose!==nb.pose),{n:na&&[na.su,na.ac,na.dmg],f:nb&&[nb.su,nb.ac,nb.dmg]});
const kara=gap=>{const G=mk();G.p[0].x=200;G.p[1].x=500;let thr=0;for(let i=0;i<12;i++){F.step(G,[i===0?MK:i===gap?LP|LK:0,0]);if(G.p[0].st==='attack'&&G.p[0].mv.lvl==='t')thr=1}return thr};
chk('kara: medium kick cancelled into a throw inside 2 frames',kara(1)===1,{});chk('no kara after the window',kara(5)===0,{});
// tackle chains
const chain=(x0,btn,hp)=>{const G=mk('coach','tank');G.p[0].x=x0;G.p[1].x=x0+60;G.p[1].hp=hp||9999;let held=0,best=0,tack=0,prev='';for(let i=0;i<900;i++){const f=G.p[0];let inp=L;if(f.st!=='attack'&&held>=(f.qc>0?18:42)){inp=R|btn;held=0}else held++;F.step(G,[inp,0]);if(f.st==='attack'&&prev!=='attack'&&f.mv.pose==='shoulder')tack++;prev=f.st;best=Math.max(best,G.p[1].combo||0);if(G.p[1].st==='down'&&best>0)break}return{best,tack}};
for(const [nm,b] of [['LK',LK],['MK',MK],['HK',HK]]){console.log(nm,'mid',chain(250,b),'corner',chain(520,b))}
chk('Tutor tackle chain reaches 3 or more',chain(250,MK).best>=3,chain(250,MK));{const G=mk('coach','tank');G.p[0].x=250;G.p[1].x=310;let mx=0;for(let i=0;i<900;i++){F.step(G,[0,0]);mx=Math.max(mx,G.p[1].jug||0)}}process.exit(ok?0:1)
