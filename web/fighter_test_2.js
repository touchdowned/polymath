const F=require('/home/claude/margin-reader-desktop/app/fighter.js');const {U,D,L,R,LP,HP,LK,HK,MP,MK}=F;let fail=0;const ok=(n,c,x)=>{console.log((c?'PASS ':'FAIL ')+n+(x!==undefined?'  '+JSON.stringify(x):''));if(!c)fail++};
const mk=(o)=>{const G=F.newGame(Object.assign({p1:{ch:'ace',sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true},o||{}));G.phase='fight';return G};const place=(G,d)=>{G.p[0].x=300-d/2;G.p[1].x=300+d/2};
{const G=mk({quiz:true});place(G,200);G.p[0].meter=110;G.p[0].cmd={t:'super'};F.step(G,[0,0]);ok('Super with a full bar opens a question, meter not yet spent',!!G.quiz&&G.p[0].meter===110,{q:G.quiz&&G.quiz.q});
 const live=G.p[1].live,tm=G.timer;for(let i=0;i<100;i++)F.step(G,[0,HP]);ok('the fight is frozen while the question is up',G.p[1].live===live&&G.p[1].st==='idle');ok('4 choices, one correct',G.quiz.choices.length===4&&G.quiz.correct>=0);
 const r=F.answerQuiz(G,G.quiz.correct);F.step(G,[0,0]);ok('right answer: Super Art comes out and the bar is spent',r&&G.p[0].st==='attack'&&G.p[0].mv.sup&&G.p[0].meter===0)}
{const G=mk({quiz:true});place(G,200);G.p[0].meter=110;G.p[0].cmd={t:'super'};F.step(G,[0,0]);const w=(G.quiz.correct+1)%4;F.answerQuiz(G,w);ok('wrong answer: Brain Freeze, bar spent',G.p[0].st==='freeze'&&G.p[0].meter===0);
 let n=0;while(G.p[0].st==='freeze'&&n<200){F.step(G,[HP,0]);n++}ok('Brain Freeze lasts 70 frames and cannot act',n===70,{n});
 const G2=mk({quiz:true});place(G2,40);G2.p[0].meter=110;G2.p[0].cmd={t:'super'};F.step(G2,[0,0]);F.answerQuiz(G2,-1);const hp=G2.p[0].hp;for(let i=0;i<30;i++)F.step(G2,[L,i===2?HP:0]);ok('a frozen fighter cannot block: the punish lands',G2.p[0].hp<hp)}
{const G=mk({quiz:true});place(G,200);G.p[0].meter=110;G.p[0].cmd={t:'super'};let n=0;F.step(G,[0,0]);while(G.quiz&&n<1000){F.step(G,[0,0]);n++}ok('no answer in 6 seconds: Brain Freeze',n===360&&G.p[0].st==='freeze',{n})}
{const G=mk({quiz:true,training:false,p2:{ch:'jab',sa:0,pal:0,cpu:8}});G.phase='fight';place(G,200);G.p[1].meter=999;G.p[1].cmd={t:'super'};F.step(G,[0,0]);let n=0;while(G.quiz&&n<200){F.step(G,[0,0]);n++}ok('a computer fighter answers by itself',n>30&&n<80&&G.lastQuiz&&G.lastQuiz.id===1,{n,ok:G.lastQuiz.ok})}
{const G=mk({quiz:true,questions:[{q:'Capital of France',answer:'Paris',wrong:['Rome','Madrid']}]});G.p[0].meter=110;G.p[0].cmd={t:'super'};F.step(G,[0,0]);ok('custom question list is used',G.quiz.q==='Capital of France'&&G.quiz.choices.length===3&&G.quiz.choices[G.quiz.correct]==='Paris')}
// input buffer: a second jab pressed 4 frames before the first recovers comes out on the first free frame
{const jm=F.CHARS.ace.moves.sLP,T=jm.su+jm.ac+jm.re+1;const t=(early)=>{const G=mk();place(G,200);let second=-1;for(let i=0;i<40;i++){F.step(G,[i===0||i===T-early?LP:0,0]);if(second<0&&i>5&&G.p[0].st==='attack'&&G.p[0].f===1)second=i}return second};
 ok('button pressed 4 frames early is buffered',t(4)===T+2,{at:t(4)});ok('button pressed 8 frames early is dropped',t(8)===-1,{at:t(8)})}
// buffered parry: forward tapped 3 frames before recovery ends still opens the parry window
{const G=mk();place(G,200);for(let i=0;i<13;i++)F.step(G,[i===0?LP:i===11?R:0,0]);for(let k=0;k<3;k++)F.step(G,[0,0]);ok('parry tap just before recovery ends is buffered',G.p[0].pHi>0,{pHi:G.p[0].pHi,st:G.p[0].st})}
// hitstop and cancels
{const hs=(b)=>{const G=mk();place(G,40);let m=0;for(let i=0;i<30;i++){F.step(G,[i===0?b:0,0]);m=Math.max(m,G.hitstop)}return m};ok('hitstop: light 4 frames, heavy 6',hs(LP)===4&&hs(HP)===6,{l:hs(LP),h:hs(HP)});
 for(const [nm,b] of [['sHK',HK],['sLK',LK],['cLK',D|LK]]){const G=mk();place(G,nm==='sLK'?30:44);let did=0,proj=0;for(let i=0;i<70;i++){const a=G.p[0];if(a.st==='attack'&&a.connected&&!did){a.cmd={t:'spec',k:'qcfP',ex:false};did=1}F.step(G,[i===0?b:0,R|D*(nm==='cLK')]);if(G.proj.length)proj=1}ok(nm+' cancels into a special on block',did===1&&proj===1&&G.p[1].hp>=G.p[1].c.hp-20,{did,proj})}
 const G=mk({quiz:false});place(G,40);G.p[0].meter=110;let sup=0;for(let i=0;i<60;i++){const a=G.p[0];if(a.st==='attack'&&a.connected&&a.mvName==='sHP'&&!sup){a.cmd={t:'super'}}F.step(G,[i===0?HP:0,0]);if(a.mv&&a.mv.sup)sup=1}ok('normal cancels into a Super Art on hit',sup===1)}
ok('every fighter has themed move names',Object.values(F.CHARS).every(c=>c.title&&c.names.qcfP&&c.names.dpP&&c.names.qcbK));
ok('sprite config covers every pose used by a move',Object.values(F.CHARS).every(c=>Object.values(c.moves).every(m=>F.SPRITE_ANIMS[m.pose])));
console.log(fail?fail+' FAILED':'ALL PASSED');
// ---- six buttons, command normals, target combos ----
{const names=['sLP','sMP','sHP','sLK','sMK','sHK','cLP','cMP','cHP','cLK','cMK','cHK','jLP','jMP','jHP','jLK','jMK','jHK'];ok('every fighter has all 18 normals',Object.values(F.CHARS).every(c=>names.every(n=>c.moves[n]&&c.moves[n].su>0)));
 const run=(ch,seq,d)=>{const G=mk({p1:{ch,sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true});place(G,d||40);let i0=0,mx=0,names=[];for(let i=0;i<90;i++){const a=G.p[0];let inp=0;if(i===0)inp=seq[0];else if(a.st==='attack'&&a.connected&&a.tcI===i0+1&&seq[i0+1]){inp=seq[i0+1];i0++}F.step(G,[inp,0]);if(a.st==='attack'&&names[names.length-1]!==a.mvName)names.push(a.mvName);mx=Math.max(mx,G.p[1].combo)}return{mx,names}};
 let r=run('jab',[MP,HP]);ok('Speed: medium punch into heavy punch combos',r.mx===2,r);r=run('coach',[LP,MP]);ok('Tutor: light punch into medium punch combos',r.mx===2,r);r=run('ace',[HP,HK]);ok('Boss: heavy punch into heavy kick combos',r.mx===2,r);
 const one=(ch,inp,frames,d,p2in)=>{const G=mk({p1:{ch,sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true});place(G,d||44);let nm='',hp=G.p[1].hp,blocked=0;for(let i=0;i<(frames||60);i++){F.step(G,[i<2?inp:0,p2in||0]);if(G.p[0].st==='attack')nm=G.p[0].mvLabel||G.p[0].mvName;if(G.p[1].st==='block')blocked=1}return{nm,dmg:hp-G.p[1].hp,blocked}};
 r=one('ace',R|MP);ok('Boss forward + medium punch is the two-hit overhead',r.nm==='Pencil Chop'&&r.dmg>60,r);r=one('ace',R|MP,60,44,R|D);ok('...and it beats a crouching block',r.dmg>0&&!r.blocked,r);r=one('ace',R|MP,60,26,R);ok('...but a standing block stops it',r.dmg<10&&r.blocked,r);
 r=one('jab',L|MK);ok('Speed back + medium kick is an overhead',r.nm==='Heel Note'&&r.dmg>0,r);r=one('jab',R|MK,60,60);ok('Speed forward + medium kick steps in',r.nm==='Quick Step'&&r.dmg>0,r);
 r=one('coach',R|HP);ok('Tutor forward + heavy punch',r.nm==='Gavel'&&r.dmg>0,r);r=one('tank',R|HP,70,56);ok('Stumper forward + heavy punch',r.nm==='Book Drop'&&r.dmg>100,r);
 {const G=mk({p1:{ch:'tank',sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true});place(G,58);let nm='',hp=G.p[1].hp;for(let i=0;i<90;i++){const a=G.p[0];F.step(G,[i<3?U|R:(a.air&&a.vy<1&&!nm?D|HP:0),0]);if(a.st==='attack')nm=a.mvLabel}ok('Stumper down + heavy punch in the air is the body splash',nm==='Cannonball'&&G.p[1].hp<hp,{nm,dmg:hp-G.p[1].hp})}
 {const G=mk({p1:{ch:'coach',sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true});place(G,36);let air=0;for(let i=0;i<50;i++){F.step(G,[i<2?D|HP:0,0]);if(G.p[1].st==='airhit')air=1}ok('Tutor crouching heavy punch launches',air===1)}
 {const G=mk();place(G,200);let nm='';for(let i=0;i<30;i++){F.step(G,[i<2?MP|MK:0,0]);if(G.p[0].st==='attack')nm=G.p[0].mvName}ok('medium punch + medium kick is the leap attack',nm==='Leap attack')}
 {const G=mk();place(G,200);G.p[0].meter=200;const seq=[D,D|R,R,R|LP|MP];let ex=0;for(let i=0;i<30;i++){F.step(G,[seq[Math.min(i>>1,3)]&(i>8?0:~0),0]);if(G.p[0].ex)ex=1}ok('light + medium punch gives the EX special',ex===1)}
 const big=F.CHARS.tank.body,mid=F.CHARS.coach.body;ok('builds: Stumper is 37% taller than Boss, Tutor 11%',big.h===1.37&&mid.h===1.11&&F.CHARS.ace.body.h===1);
 let done=0;for(const a of Object.keys(F.CHARS))for(const b of Object.keys(F.CHARS)){const r=F.simulate({a,b,la:6,lb:6,sa2:1});if(r&&(r.over||r.G.p.every(f=>isFinite(f.hp)&&isFinite(f.x))))done++}ok('all 16 computer-vs-computer pairings run cleanly',done===16,{done})}
console.log(fail?fail+' FAILED':'ALL PASSED');
// ---- authentic inputs and new moves ----
{const press=(G,seq)=>{let nm='';for(const inp of seq){F.step(G,[inp,0]);const a=G.p[0];if(a.st==='attack'&&a.mvLabel)nm=a.mvLabel}for(let i=0;i<12;i++){F.step(G,[0,0]);const a=G.p[0];if(a.st==='attack'&&a.mvLabel)nm=nm||a.mvLabel}return nm};
 const C=(ch)=>{const G=mk({p1:{ch,sa:0,pal:0},p2:{ch:'ace',sa:0,pal:0},training:true});place(G,200);return G},rep=(v,n)=>Array(n).fill(v);
 ok('Tutor: hold back, then forward + kick is the tackle',press(C('coach'),rep(L,45).concat([R,R|HK]))==='Office Hours Tackle');
 ok('Tutor: without the charge the tackle does not come out',press(C('coach'),rep(L,15).concat([R,R|HK]))!=='Office Hours Tackle');
 ok('Tutor: hold down, then up + punch is the headbutt',press(C('coach'),rep(D,45).concat([U,U|HP]))==='Head Start');
 ok('Tutor: hold down, then up + kick is the knee drop',press(C('coach'),rep(D,45).concat([U,U|MK]))==='Deadline Drop');
 const circle=[R,R,R|D,D,D,D|L,L,L,L|U,U];
 ok('Stumper: full circle + punch is the big grab',press(C('tank'),circle.concat([U|HP]))==='All-Nighter Slam');
 ok('Stumper: full circle + kick is the running grab',press(C('tank'),circle.concat([U|HK]))==='Hallway Tackle');
 ok('Stumper: half circle back + punch is the clap',press(C('tank'),[R,R,R|D,D,D,D|L,L,L|MP])==='Textbook Clap');
 ok('Stumper: half circle back + kick is the toss',press(C('tank'),[R,R,R|D,D,D,D|L,L,L|MK])==='Detention Toss');
 ok('Stumper: quarter circle forward + kick is the charge',press(C('tank'),[D,D,D|R,R,R|HK])==='Backpack Bash');
 {const G=C('tank');G.p[0].meter=999;let q=0;for(const inp of [R,D,L,U,R,D,L,U|HP]){F.step(G,[inp,0])}for(let i=0;i<10;i++)F.step(G,[0,0]);ok('Stumper: two full circles + punch is the first Super Art',G.p[0].mv&&G.p[0].mv.sup===1||G.p[0].mvName==='Final Exam Buster',{mv:G.p[0].mvName})}
 {const G=C('tank');place(G,60);let air=0,dmg0=G.p[1].hp;G.p[0].cmd={t:'spec',k:'dpP',ex:false};for(let i=0;i<60;i++)F.step(G,[0,0]);ok('Stumper anti-air grab whiffs on a standing opponent',G.p[1].hp===dmg0);
  const G2=C('tank');place(G2,70);let hit=0;for(let i=0;i<80;i++){if(G2.p[1].air&&G2.p[1].vy<2&&!hit&&G2.p[0].st==='idle'){G2.p[0].cmd={t:'spec',k:'dpP',ex:false};hit=1}F.step(G2,[0,i<3?U|L:0])}ok('...and catches a jumping one',G2.p[1].hp<G2.p[1].c.hp,{hp:G2.p[1].hp})}
 {const G=C('ace');let nm='';const seq=[U|R,U|R,U|R].concat(rep(0,8)).concat([D,D|L,L,L|HK]);for(const inp of seq.concat(rep(0,6))){F.step(G,[inp,0]);if(G.p[0].st==='attack')nm=G.p[0].mvName}ok('Boss: quarter circle back + kick in the air is the air spin kick',nm.indexOf('airspin')===0,{nm})}
 {const G=C('ace');let fired=0;for(let i=0;i<70;i++){F.step(G,[i<2?HP|HK:0,0]);if(G.p[0].buff)fired=1}ok('heavy punch + heavy kick is the taunt, and it powers you up',fired===1&&G.p[0].buff===1)}
 {const t=(ch)=>{const G=C(ch);let n=0,seen=0;for(let i=0;i<80;i++){F.step(G,[i<14?U:0,0]);if(G.p[0].air){n++;seen=1}else if(seen)break}return n};ok('jump air time matches the source (34 frames; 35 for Stumper)',Math.abs(t('ace')-34)<=1&&Math.abs(t('tank')-35)<=1,{ace:t('ace'),tank:t('tank')})}
 {const G=C('coach');const ys=[];for(const s2 of [0,1,2]){const g=C('coach');g.p[0].cmd={t:'spec',k:'qcfP',ex:false};g.p[0].cmd.str=s2;F.step(g,[0,0]);g.p[0].str=s2;for(let i=0;i<40;i++)F.step(g,[0,0]);ys.push(g.proj[0]?Math.round(g.proj[0].y):-1)}ok('Tutor projectile: heavier buttons fly higher',ys[0]<ys[1]&&ys[1]<ys[2],{ys})}}
console.log(fail?fail+' FAILED':'ALL PASSED');
