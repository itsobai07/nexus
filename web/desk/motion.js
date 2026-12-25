/* Eyes for a camera that stands still. It learns how the place looks when nothing happens, so rain, leaves, flicker and a cloud are no movement.
   What is left is followed from picture to picture: a thing keeps its number behind a pole, and it only counts when it really goes somewhere.
   No picture is kept and nobody is recognized. "Person" and "car" are guesses from shape and pace, and only said when they stay the same. */
const MW=160,MH=90
function motionEyes(){
 const N=MW*MH,mean=new Float32Array(N),noise=new Float32Array(N).fill(9),busy=new Float32Array(N),mask=new Uint8Array(N),soft=new Uint8Array(N),seen=new Int32Array(N),stack=new Int32Array(N),heat=new Float32Array(40*23)
 let taught=0,tracks=[],count=0,last=0,passed={person:0,car:0,thing:0},level=[],jump=0,counting=true
 /* A clip starts again: the place is known, but the same people are not counted twice. */
 const again=()=>{tracks=[];counting=false;last=0}
 const reset=()=>{taught=0;tracks=[];noise.fill(9);busy.fill(0)}
 /* gray: one brightness for every point, 160 x 90. at: milliseconds. */
 function look(gray,at){
  const dt=last?Math.min(1,Math.max(.03,(at-last)/1000)):.12;last=at
  if(!taught){mean.set(gray);taught=1;return state(at)}
  // A cloud or the camera's own exposure changes everything a little. That part is taken out first.
  const shift=[];for(let i=0;i<N;i+=97)shift.push(gray[i]-mean[i]);shift.sort((a,b)=>a-b);const light=shift[shift.length>>1]
  const learn=taught<24?.16:.018;let many=0
  for(let i=0;i<N;i++){const d=gray[i]-mean[i]-light,a=Math.abs(d),limit=Math.max(11,noise[i]*2.9+busy[i]*26),hit=a>limit;mask[i]=hit?1:0;if(hit)many++
   // Leaves and water move all the time at the same place. There it takes more to count.
   busy[i]+=((hit?1:0)-busy[i])*(taught<24?.05:.012);const slow=hit&&taught>=24?learn*.22:learn;mean[i]+=(gray[i]-mean[i])*slow;if(!hit||taught<24)noise[i]+=(Math.min(a,30)-noise[i])*.05}
  taught++;const share=many/N
  // Another view, a cut or a blackout: learn the place again instead of marking everything.
  if(share>.42){if(++jump>3){reset();jump=0}for(const t of tracks)t.lost+=dt;level.push(0);return state(at,true)}jump=0
  if(taught<14)return state(at)
  // One lonely point is noise. Points with neighbours stay, small gaps close.
  for(let y=1;y<MH-1;y++)for(let x=1;x<MW-1;x++){const i=y*MW+x,s=mask[i-1]+mask[i+1]+mask[i-MW]+mask[i+MW]+mask[i-MW-1]+mask[i-MW+1]+mask[i+MW-1]+mask[i+MW+1];soft[i]=mask[i]?s>1?1:0:s>4?1:0}
  const spots=[];seen.fill(0);let mark=0
  for(let i=0;i<N;i++){if(!soft[i]||seen[i])continue;mark++;let top=0,n=0,x0=MW,y0=MH,x1=0,y1=0,sx=0,sy=0;stack[top++]=i;seen[i]=mark
   while(top){const p=stack[--top],x=p%MW,y=p/MW|0;n++;sx+=x;sy+=y;if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y
    for(let dy=-2;dy<=2;dy++)for(let dx=-2;dx<=2;dx++){const X=x+dx,Y=y+dy;if(X<0||Y<0||X>=MW||Y>=MH)continue;const q=Y*MW+X;if(soft[q]&&!seen[q]){seen[q]=mark;stack[top++]=q}}}
   if(n>=7&&x1-x0>0&&y1-y0>0)spots.push({x:sx/n,y:sy/n,w:x1-x0+1,h:y1-y0+1,n,r:[x0,y0,x1+1,y1+1]})}
  spots.sort((a,b)=>b.n-a.n);spots.length=Math.min(spots.length,24)
  // Everything known is expected a bit further on. The nearest fitting spot is the same thing.
  for(const t of tracks){t.px=t.x+t.vx*dt;t.py=t.y+t.vy*dt;t.hit=null}
  const pairs=[];for(const t of tracks)for(const s of spots){const far=Math.hypot(s.x-t.px,s.y-t.py),reach=5+Math.max(t.w,t.h)*.7+Math.hypot(t.vx,t.vy)*dt+t.lost*6,size=Math.max(s.n,t.n)/Math.min(s.n,t.n);if(far<reach&&size<5.5)pairs.push([far/reach+Math.log(size)*.22,t,s])}
  pairs.sort((a,b)=>a[0]-b[0]);const used=new Set;for(const[,t,s]of pairs)if(!t.hit&&!used.has(s)){t.hit=s;used.add(s)}
  let pace=0
  for(const t of tracks){const s=t.hit;if(!s){t.lost+=dt;t.x=t.px;t.y=t.py;t.vx*=.9;t.vy*=.9;for(const k of[0,2])t.r[k]+=t.vx*dt;for(const k of[1,3])t.r[k]+=t.vy*dt;continue}
   const a=t.age<4?.75:.5,b=t.age<4?.5:.24,ex=s.x-t.px,ey=s.y-t.py;t.x=t.px+ex*a;t.y=t.py+ey*a;t.vx+=ex*b/dt*.6;t.vy+=ey*b/dt*.6;t.w+=(s.w-t.w)*.3;t.h+=(s.h-t.h)*.3;t.n+=(s.n-t.n)*.3;for(let k=0;k<4;k++)t.r[k]+=(s.r[k]-t.r[k])*.55
   t.lost=0;t.age++;t.time+=dt;if(!(t.age%2)){t.path.push([t.x,t.y]);if(t.path.length>26)t.path.shift()}t.far=Math.max(t.far,Math.hypot(t.x-t.x0,t.y-t.y0));t.way+=Math.hypot(ex,ey);const v=Math.hypot(t.vx,t.vy);t.v+=(v-t.v)*.2;pace+=Math.min(v,40)*Math.min(t.n,200)/200
   // It must have gone somewhere. A flag moves a lot and gets nowhere.
   if(!t.real&&t.age>4&&t.far>Math.max(3.5,Math.min(t.w,t.h)*.55)){t.real=true;t.id=count=count%99+1}
   if(t.real){const kind=guess(t);t.votes[kind]=(t.votes[kind]||0)+1;const best=Object.keys(t.votes).sort((p,q)=>t.votes[q]-t.votes[p])[0],all=t.votes.person+t.votes.car+t.votes.thing||1;t.kind=t.votes[best]>5&&t.votes[best]/all>.66?best:'thing';if(!t.told&&t.time>1.2){t.told=true;if(counting)passed[t.kind]++}
    const c=(Math.min(22,t.y/4|0))*40+Math.min(39,t.x/4|0);heat[c]=Math.min(1,heat[c]+.02)}}
  for(const s of spots)if(!used.has(s)&&tracks.length<30)tracks.push({x:s.x,y:s.y,x0:s.x,y0:s.y,px:s.x,py:s.y,vx:0,vy:0,v:0,w:s.w,h:s.h,n:s.n,r:[...s.r],path:[[s.x,s.y]],lost:0,age:1,time:0,far:0,way:0,real:false,votes:{person:0,car:0,thing:0},kind:'thing',id:0})
  tracks=tracks.filter(t=>t.lost<(t.real?1.6:.35)&&t.x>-6&&t.y>-6&&t.x<MW+6&&t.y<MH+6);for(let i=0;i<heat.length;i++)heat[i]*=.9996
  level.push(Math.min(1,pace/30));return state(at)}
 /* A walker is taller than wide and slow for its size, a car is wide and crosses many of its own lengths. */
 const guess=t=>{const tall=t.h/t.w,big=Math.sqrt(t.w*t.h),own=t.v/Math.max(3,big);if(tall>1.25&&t.w<26&&own<1.5)return'person';if(tall<1.15&&big>6&&(own>.5||big>13)&&t.v>3)return'car';return'thing'}
 function state(at,cut){if(level.length>240)level=level.slice(-240);const live=tracks.filter(t=>t.real&&t.lost<1.2);
  return{ready:taught>=24,part:Math.min(1,taught/24),cut:!!cut,things:live.map(t=>({id:t.id,kind:t.kind,r:t.r,x:t.x,y:t.y,vx:t.vx,vy:t.vy,v:t.v,still:t.v<1.2&&t.time>2,lost:t.lost,time:t.time,path:t.path,n:t.n})),passed:{...passed},level,heat}}
 return{look,reset,again}}
/* What he should look at: the biggest and quickest, but not a new one every second. */
function mostAlive(things,now){const worth=t=>Math.sqrt(t.n)*(1+Math.min(t.v,20)/9)*(t.kind==='thing'?.7:1)*(t.lost?.6:1),best=[...things].sort((a,b)=>worth(b)-worth(a))[0],old=things.find(t=>t.id===now);return old&&(!best||worth(old)*1.7>worth(best))?old:best||null}
const wayWord=t=>t.still?'stands':Math.abs(t.vx)>Math.abs(t.vy)*1.3?t.vx>0?'goes right':'goes left':t.vy>0?'comes closer':'goes away'
if(typeof module==='object')module.exports={motionEyes,mostAlive,wayWord,MW,MH}
