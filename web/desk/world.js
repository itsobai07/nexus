/* The Live World: full pages of real facts. While one is open the 3D picture of NYX sleeps, so nothing here has to fight for the graphics card. */
const big=n=>n>=1e6?(n/1e6).toFixed(1)+' million':Math.round(n).toLocaleString('en'),ago=s=>{const m=Math.round((Date.now()/1000-s)/60);return m<1?'just now':m<60?m+' min ago':m<1440?Math.round(m/60)+' h ago':Math.round(m/1440)+' days ago'}
const worldBox=el('section','ui');worldBox.id='world';worldBox.setAttribute('aria-label','Live World');document.body.append(worldBox)
const wNav=el('nav','wnav'),wPage=el('div','wpage'),wFoot=el('p','wfoot');worldBox.append(wPage,wNav,wFoot)
const world={on:false,name:'',scene:null,timer:0,data:{},run:0},SCENES={},landName=c=>{try{return new Intl.DisplayNames(['en'],{type:'region'}).of(c)}catch{return c}}
/* Grey shapes of what is coming, instead of a sentence that asks for patience */
function skel(kind='rows',n=8){const b=el('div','skel '+kind);b.setAttribute('role','status');b.setAttribute('aria-label','Loading');for(let i=0;i<n;i++){const r=el('div');r.style.setProperty('--i',i);r.append(el('i'),el('span'),el('small'));b.append(r)}return b}
const fact3=(k,v,cls='')=>{const r=el('div','fact '+cls);r.append(el('span','',k),el('b','',v));return r}
/* The logos of programs: by the name of the running program, or by title */
async function faces(kind,names,put){if(!names.length)return;try{const r=await api('icons',{[kind]:names});for(const n of names)if(r.icons[n])put(n,r.icons[n])}catch(e){}}
const faceOf=(name,src)=>{const b=el('span','logo');if(src){const i=el('img');i.src=src;i.alt='';b.append(i);b.classList.add('real')}else b.append(mono(name));return b}
SCENES.Earth={} // earth.js
SCENES['My PC']={} // guard.js
SCENES['Weak spots']={}
SCENES.Cameras={} // cameras.js
/* ---- The stage around the pages ---- */
const PAGE={page:true,frame(){},fit(){}}
async function goWorld(name='Earth',extra){if(who!=='owner'||show.place!=='desk')return;if(!SCENES[name])name='Earth';for(const w of wins.values())w.classList.add('off');front=null;marked();const s=SCENES[name],same=world.scene===s;if(world.scene&&!same)world.scene.close?.(world.scene);clearTimeout(world.timer);world.on=true;world.name=name;world.scene=s;view=PAGE;document.body.classList.add('inworld');document.body.dataset.scene=name
 if(!s.built){s.built=true;s.build?.(s)}if(!same)wPage.replaceChildren();wFoot.textContent='';wNav.replaceChildren(...Object.keys(SCENES).map(n=>press1(n===name?'on':'',n,()=>goWorld(n),ICON[SCENES[n].icon])),press1('leave','Back to NYX',()=>leaveWorld(),ICON.nyx));s.open?.(s,extra);dockMarks();if(!s.part)return;if(world.data[name])s.data(s,world.data[name]);else s.wait?.(s)
 const id=++world.run,load=async()=>{if(id!==world.run||!world.on)return;if(!document.hidden||!world.data[name]){try{const d=await api('world',{part:s.part},60000);if(id!==world.run||!world.on)return;world.data[name]=d;s.data(s,d);wFoot.textContent='Source: '+d.source}catch(e){if(id!==world.run)return;if(!world.data[name]){const b=el('div','wnone');b.append(el('h2','','No answer'),el('p','',e.message),press1('pill','Try again',()=>goWorld(name)));wPage.replaceChildren(b)}}}world.timer=setTimeout(load,s.soon?.(s)||s.every)};await load()}
function leaveWorld(){if(!world.on)return;clearTimeout(world.timer);world.run++;world.on=false;world.scene?.close?.(world.scene);world.scene=null;view=null;prev=performance.now();document.body.classList.remove('inworld');delete document.body.dataset.scene;dockMarks();if(calm)advance(.3)}
addEventListener('keydown',e=>{if(world.on&&e.key==='Escape'&&!writing(e.target)&&!front&&!$('.pop'))world.scene?.back?.(world.scene)||leaveWorld()})
