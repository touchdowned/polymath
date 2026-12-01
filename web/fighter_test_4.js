const F=require('/home/claude/margin-reader-desktop/app/fighter.js');const {L,R,LP,LK}=F;let ok=true;
const t=(dir)=>{const G=F.newGame({p1:{ch:'ace',sa:0,pal:0},p2:{ch:'jab',sa:0,pal:0},training:true});G.phase='fight';G.p[0].x=300;G.p[1].x=326;const hp=G.p[1].hp;for(let i=0;i<90;i++)F.step(G,[i===2?dir|LP|LK:i<2?dir:0,0]);return{side:Math.sign(G.p[1].x-G.p[0].x),dmg:hp-G.p[1].hp}};
const f=t(0),b=t(L);console.log('forward',f,'back',b);ok=f.side===1&&b.side===-1&&f.dmg>0&&b.dmg>0;console.log(ok?'ALL PASSED':'FAIL');process.exit(ok?0:1)
