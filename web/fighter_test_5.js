const F=require('/home/claude/margin-reader-desktop/app/fighter.js');const {U,D,L,R,LP,HP,LK,HK,MP,MK}=F;let ok=true;const chk=(n,c,x)=>{console.log((c?'PASS ':'FAIL ')+n,JSON.stringify(x));if(!c)ok=false};
const mk=(a,b)=>{const G=F.newGame({p1:{ch:a,sa:2,pal:0},p2:{ch:b,sa:0,pal:0},training:true,infMeter:true});G.phase='fight';return G};
const part=(gap,first)=>{const G=mk('coach','tank');G.p[0].x=200;G.p[1].x=500;let got=0;const seq=[];for(let i=0;i<first;i++)seq.push(L);for(let i=0;i<gap;i++)seq.push(0);for(let i=0;i<44-first;i++)seq.push(L);seq.push(R|MK);for(let i=0;i<6;i++)seq.push(0);for(const s of seq){F.step(G,[s,0]);if(G.p[0].st==='attack'&&G.p[0].mv.pose==='shoulder')got=1}return got};
chk('charge survives a 6-frame release (partitioning)',part(6,30)===1,{});chk('charge is lost after a 20-frame release',part(20,30)===0,{});
// wall bounce: heavy Ruler Kick near the corner
{const run=(btn)=>{const G=mk('ace','jab');G.p[0].x=470;G.p[1].x=510;let wb=0;for(let i=0;i<120;i++){if(i===1)G.p[0].cmd={t:'spec',k:'qcfK',ex:false,str:btn};F.step(G,[0,0]);if(G.msg&&G.msg.t==='WALL BOUNCE')wb=1}return wb};chk('heavy Ruler Kick wall-bounces in the corner, light does not',run(2)===1&&run(0)===0,{h:run(2),l:run(0)})}
// barrier super keeps the opponent juggled
{const G=mk('coach','ace');G.p[0].x=300;G.p[1].x=372;G.p[0].meter=999;let hits=0,air=0;G.p[0].cmd={t:'super'};for(let i=0;i<260;i++){F.step(G,[0,0]);hits=Math.max(hits,G.p[1].combo||0);if(G.p[1].st==='airhit')air++}chk('Study Wall juggles on contact',hits>=3&&air>30,{hits,air})}
process.exit(ok?0:1)
