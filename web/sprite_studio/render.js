/* Sprite studio driver: node render.js [preview]  ->  writes app/assets/fighters/<fighter>_sprites[_2|_3].png */
const pw=require('playwright'),fs=require('fs'),path=require('path'),http=require('http');
const ROOT=path.resolve(__dirname,'../..'),OUT=path.join(ROOT,'app/assets/fighters/'),types={'.js':'application/javascript','.html':'text/html','.json':'application/json','.png':'image/png'};
const srv=http.createServer((q,r)=>{const f=path.join(ROOT,decodeURIComponent(q.url.split('?')[0]));fs.readFile(f,(e,b)=>{if(e){r.writeHead(404);return r.end()}r.writeHead(200,{'content-type':types[path.extname(f)]||'application/octet-stream'});r.end(b)})}).listen(8766);
(async()=>{const C=await pw.chromium.launch({args:['--use-gl=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});const p=await C.newPage();p.on('pageerror',e=>console.log('[pageerror]',e.message));p.on('console',m=>{if(m.type()==='error')console.log('[console]',m.text().slice(0,300))});
  await p.goto('http://localhost:8766/web/sprite_studio/render.html');await p.waitForFunction(()=>window.ready);
  const save=(name,data)=>fs.writeFileSync(name,Buffer.from(data.split(',')[1],'base64'));
  if(process.env.FLAGS)await p.evaluate(f=>{window.FLAGS=JSON.parse(f)},process.env.FLAGS);
  if(process.argv[2]==='probe'){console.log(await p.evaluate(c=>window.probe(c),process.argv[3]))}
  else if(process.argv[2]==='dbg'){save(path.join(__dirname,'out','dbg.png'),await p.evaluate(([c,w])=>window.dbg(c,w),[process.argv[3],process.argv[4]]))}
  else if(process.argv[2]==='preview'){const only=(process.argv[4]||'idle,walk,crouch,cross,roundhouse,upper,jkick,down').split(',');for(const ch of (process.argv[3]||'ace,jab,coach,tank').split(',')){const t=Date.now();save(path.join(__dirname,'out',ch+'_preview.png'),await p.evaluate(([c,o])=>window.sheet(c,0,o),[ch,only]));console.log(ch,'preview',Date.now()-t,'ms')}}
  else{const AN={};for(const ch of (process.argv[2]||'ace,jab,coach,tank').split(','))for(let pal=0;pal<3;pal++){const t=Date.now(),name=await p.evaluate(([c,i])=>PMFight.ASSETS.fighters[c].sheets[i],[ch,pal]);save(OUT+name,await p.evaluate(([c,i])=>window.sheet(c,i),[ch,pal]));if(pal===0)AN[ch]=await p.evaluate(()=>window.lastAnchors);console.log(name,Math.round((Date.now()-t)/1000)+'s')}
    fs.writeFileSync(path.join(ROOT,'app/fighter_anchors.js'),'/* made by web/sprite_studio: for every sprite frame, where the belt ends (waist x, y) and the tie (neck x, y) attach, in pixels from the feet anchor */\n(typeof window!=="undefined"?window:globalThis).PMFightAnchors='+JSON.stringify(AN)+';\n')}
  await C.close();srv.close()})().catch(e=>{console.log('ERR',e.message);process.exit(1)});
