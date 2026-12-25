// Audio stays on loopback. Only an explicit wake button can arm the microphone.
const FOLLOW_UP=20000
let hands=null,armId=0,arming=false
function wakePhrase(text){return /^(?:(?:hey|hi|hello)[ ,.]+)?(?:nyx|nix|nex|niks|knicks)[.!?]*$/i.test(text.trim())}
function endPhrase(text){return /^(?:that['’]s all|that is all|go to sleep|stand down)(?:[, ]+nyx)?[.!?]*$/i.test(text.trim())}
function armLabel(label){
 $('wake').textContent=label
 $('wake').setAttribute('aria-pressed',String(!!hands||arming))
}
function clearClip(h){
 h.frames=[];h.before=[];h.started=0;h.last=0;h.voiced=0
}
function standby(){
 if(!hands)return
 hands.prefix='';hands.mode='standby';hands.until=0;hands.generation++;clearClip(hands)
 armLabel('Standby');$('timing').textContent='Local mic · say NYX'
}
function followAfterReply(){
 if(!hands||hands.mode!=='waiting'||playback||activeJob||approval)return
 hands.mode='active';hands.until=performance.now()+FOLLOW_UP
 hands.ignore=performance.now()+350;clearClip(hands);armLabel('Listening')
 $('timing').textContent='20 s for a follow-up'
}
window.followAfterReply=followAfterReply
function disarm(){
 armId++;arming=false
 const h=hands;hands=null
 if(h){
  clearInterval(h.timer)
  h.stream.getTracks().forEach(t=>t.stop())
  h.src.disconnect();h.node.disconnect();h.ctx.close()
 }
 armLabel('Wake off')
}
async function recognizeClip(h,frames){
 const generation=h.generation,mode=h.mode
 h.busy=true
 try{
  const r=await api('voice',{audio:toWave(frames,h.ctx.sampleRate),language:'en',listen:true,quality:true})
  if(h!==hands||generation!==h.generation||mode!==h.mode)return
  const text=r.text.trim()
  if(!text||/^(?:um+|uh+|hm+|mm+|ah+|uh.huh|thanks for watching|thank you for watching)[.!?]*$/i.test(text)||/^[[(]/.test(text))return
  if(mode==='standby'){
   if(!wakePhrase(text))return
   chirp();h.mode='waiting';expand(true);phase('LISTENING')
   $('reply').textContent='Listening, NitroCrack.';followAfterReply()
   return
  }
  if(endPhrase(text)){standby();phase('READY');$('reply').textContent='Standing by.';return}
  if(wakePhrase(text)){chirp();h.mode='waiting';followAfterReply();return}
  if(/(?:\bum+|\buh+|\band|\bactually)[,.… ]*$/i.test(text)){
   h.prefix=text;h.until=performance.now()+FOLLOW_UP
   $('reply').textContent=text;return
  }
  const command=(h.prefix?h.prefix+' ':'')+text
  h.prefix='';h.mode='waiting';armLabel('Active')
  heard(r.ms)
  sendTranscript(command,r.review)
 }catch(e){
  if(h===hands&&generation===h.generation){disarm();answer(e.message,false)}
 }finally{h.busy=false}
}
function captureFrame(h,frame,now){
 if(h!==hands||h.busy||h.mode==='waiting'||playback||activeJob||approval||held||now<h.ignore)return
 const power=Math.sqrt(frame.reduce((s,v)=>s+v*v,0)/frame.length)
 const speech=power>Math.max(.013,h.floor*3.3)
 if(!h.started&&!speech)h.floor=.97*h.floor+.03*Math.min(power,.02)
 if(speech){
  if(!h.started){h.started=now;h.frames=h.before.splice(0)}
  h.last=now;h.voiced+=frame.length/h.ctx.sampleRate
 }
 if(!h.started){
  h.before.push(frame)
  if(h.before.length>5)h.before.shift()
  return
 }
 volume=Math.min(1,power*9)
 h.frames.push(frame)
 const waiting=h.mode==='standby'
 if(now-h.last<(waiting?390:talkOnly?1600:950)&&now-h.started<(waiting?2400:28500))return
 const clip=h.frames,ok=h.voiced>.14&&(!waiting||h.voiced<1.55)
 clearClip(h);volume=0
 if(ok)recognizeClip(h,clip)
}
async function toggleWake(){
 if(hands||arming){disarm();interrupt();return}
 if(voiceMuted||state.guest||held||activeJob||approval)return
 const id=++armId;arming=true;armLabel('Allow mic');unlockSound()
 let stream,ctx
 try{
  stream=await navigator.mediaDevices.getUserMedia(microphoneOptions())
  if(id!==armId){stream.getTracks().forEach(t=>t.stop());return}
  ctx=inputContext()
  const src=ctx.createMediaStreamSource(stream),node=ctx.createScriptProcessor(1024,1,1)
  const h=hands={stream,ctx,src,node,generation:0,ignore:0,floor:.003}
  arming=false;standby()
  node.onaudioprocess=e=>captureFrame(h,e.inputBuffer.getChannelData(0).slice(),performance.now())
  src.connect(node);node.connect(ctx.destination)
  h.timer=setInterval(()=>{
   if(h.mode==='active'&&!h.busy&&!h.started){
    const left=h.until-performance.now()
    if(left<=0){standby();phase('READY');$('reply').textContent='Standing by.'}
    else $('timing').textContent=Math.ceil(left/1000)+' s for a follow-up'
   }
  },250)
  stream.getTracks()[0].onended=()=>{if(h===hands)disarm()}
  await ctx.resume()
 }catch{
  stream?.getTracks().forEach(t=>t.stop())
  if(id===armId){disarm();answer('Microphone unavailable. Use text or check Windows permission.',false)}
 }
}
$('wake').onclick=toggleWake
$('quiet').onclick=()=>{
 voiceMuted=!voiceMuted
 if(voiceMuted){disarm();interrupt()}
 $('quiet').textContent=voiceMuted?'Unmute':'Mute'
 $('quiet').setAttribute('aria-pressed',String(voiceMuted))
 $('mic').disabled=$('wake').disabled=voiceMuted||!!state.guest
}
window.addEventListener('pagehide',()=>{disarm();stopAudio()})
