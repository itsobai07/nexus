let pendingStream=null,recording=null,volume=0,talking=false,press=0,held=false,pHeld=false
function microphoneOptions(){
 const audio={channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}
 if(prefs.micId)audio.deviceId={exact:prefs.micId}
 return {audio}
}
function micPicker(){
 const select=el('select')
 select.add(new Option('System default',''));select.setAttribute('aria-label','Microphone')
 const media=globalThis.navigator?.mediaDevices
 if(media?.enumerateDevices)media.enumerateDevices().then(list=>{
  let n=0
  for(const d of list)if(d.kind==='audioinput'&&d.deviceId&&d.deviceId!=='default'){
   n++;select.add(new Option(d.label||'Microphone '+n,d.deviceId))
  }
  if(prefs.micId&&!list.some(d=>d.deviceId===prefs.micId))select.add(new Option('Missing input',prefs.micId))
  select.value=prefs.micId||''
 }).catch(()=>note('Allow microphone access to list devices.'))
 select.onchange=()=>{disarm();pref('micId',select.value);note('Input updated. Use Test mic to check it.')}
 return select
}
let sampleClip=null
function clearSample(){
 sampleClip=null;$('micCheck').hidden=true
 $('micPlayback').pause?.();$('micPlayback').removeAttribute('src')
}
$('clearMic').onclick=clearSample
$('testMic').onclick=()=>{
 if(recording?.test){finish();return}
 if(held||activeJob||approval||voiceMuted||state.guest)return
 listen(false,true)
}
$('retryMic').onclick=async()=>{
 const clip=sampleClip,original=$('prompt').value
 if(!clip||held||voiceMuted||activeJob)return
 $('retryMic').disabled=true;$('micResult').textContent='Rechecking locally...'
 try{
  const r=await api('voice',{audio:clip,language:'en',quality:true,careful:true,listen:true})
  if(clip===sampleClip){
   $('micResult').textContent='Second pass ('+r.ms+' ms)  '+(r.text||'No speech detected.')
   if(r.text&&$('phase').textContent==='REVIEW'&&$('prompt').value===original)$('prompt').value=r.text
  }
 }catch(e){if(clip===sampleClip)$('micResult').textContent=e.message}
 finally{$('retryMic').disabled=false}
}
function checkSample(audio,r,frames){
 let peak=0,total=0,count=0
 for(const frame of frames)for(const v of frame){peak=Math.max(peak,Math.abs(v));total+=v*v;count++}
 const level=peak>=.998?'Possible clipping.':Math.sqrt(total/count)<.008?'Very quiet input.':''
 sampleClip=audio;$('micCheck').hidden=false
 $('micResult').textContent=level+' Local transcript ('+r.ms+' ms)  '+(r.text||'No speech detected.')
 $('micPlayback').src='data:audio/wav;base64,'+audio
 $('reply').textContent='Mic check finished. No command sent.';phase('READY')
 $('timing').textContent='Replay or retry the same recording.'
}

function inputContext(){
 // Let the browser resample with anti-aliasing instead of dropping samples.
 try{return new AudioContext({sampleRate:16000})}catch{return new AudioContext()}
}
function sendTranscript(text,uncertain=false){
 if(!prefs.reviewVoice&&!uncertain)return submit(text)
 expand(true);phase('REVIEW')
 $('reply').textContent='Check what I heard. Edit below and press Send.'
 $('timing').textContent='Waiting for your review'
 $('prompt').value=text;$('prompt').focus()
}
function silence(){
 pendingStream?.getTracks().forEach(t=>t.stop());pendingStream=null
 const r=recording;recording=null;$('testMic').textContent='Test mic';volume=0;$('mic').classList.remove('hot')
 if(r){clearTimeout(r.timer);clearInterval(r.captions);r.stream.getTracks().forEach(t=>t.stop());r.src.disconnect();r.node.disconnect();r.ctx.close()}
}
window.stopAudio=()=>{
 clearSample();press++;held=false;pHeld=false;silence();cancelSpeech()
}
function heard(ms){
 $('hearTime').textContent='Hearing '+ms+' ms'
 $('timing').textContent='Hold the mic to talk'
 $('speakTime').textContent=''
}
function toWave(frames,rate){
 const n=frames.reduce((n,f)=>n+f.length,0),samples=new Float32Array(n)
 let off=0;for(let f of frames){samples.set(f,off);off+=f.length}
 const length=Math.min(480000,Math.floor(n*16000/rate)),buf=new ArrayBuffer(44+2*length),v=new DataView(buf)
 function label(i,s){for(let j=0;j<s.length;j++)v.setUint8(i+j,s.charCodeAt(j))}
 const a=(i,n)=>v.setUint32(i,n,true),b=(i,n)=>v.setUint16(i,n,true)
 label(0,'RIFF');a(4,36+length*2);label(8,'WAVEfmt ');a(16,16);b(20,1);b(22,1);a(24,16000);a(28,32000);b(32,2);b(34,16);label(36,'data');a(40,length*2)
 for(let i=0;i<length;i++){
  const start=Math.floor(i*rate/16000),end=Math.max(start+1,Math.floor((i+1)*rate/16000))
  let sum=0
  for(let j=start;j<end;j++)sum+=samples[j]
  v.setInt16(44+2*i,Math.min(1,Math.max(-1,sum/(end-start)))*32767,true)
 }
 let raw='';const bytes=new Uint8Array(buf);for(let i=0;i<bytes.length;i+=16000)raw+=String.fromCharCode(...bytes.slice(i,i+16000))
 return btoa(raw)
}
async function caption(r){
 if(r!==recording||r.busy||!r.frames.length||r.version==null)return
 r.busy=true
 try{
  const {text}=await api('voice',{audio:toWave(r.frames,r.ctx.sampleRate),language:r.language,partial:true,version:r.version})
  if(recording===r&&text){$('reply').textContent=text;$('reply').scrollTop=$('reply').scrollHeight}
 }catch{/* Only the complete recording reports errors. */}
 finally{r.busy=false}
}
async function listen(fromP=false,test=false){
 warmVoice()
 if(held||state.guest||voiceMuted)return
 disarm();unlockSound()
 const reset=interrupt(true);held=true;pHeld=fromP;const seq=press

 expand(true);$('mic').focus();phase('MIC');$('reply').textContent='Hold to speak, release to send.'
 let stream
 try{
 stream=await navigator.mediaDevices.getUserMedia(microphoneOptions())
 if(!held||seq!==press){stream.getTracks().forEach(t=>t.stop());return}
 pendingStream=stream
 const ready=await reset
 if(!held||seq!==press)return
 pendingStream=null
 if(ready?.version==null){stream.getTracks().forEach(t=>t.stop());held=false;silence();answer('Reconnect to the Windows companion.',false);return}
 const ctx=inputContext(),src=ctx.createMediaStreamSource(stream),node=ctx.createScriptProcessor(1024,1,1)
 const r=recording={stream,ctx,node,src,frames:[],test,timer:setTimeout(finish,test?6000:29500),language:'en',version:ready.version}
 if(!test&&state.speech==='whisper.cpp')r.captions=setInterval(()=>caption(r),2400)
 if(test)$('testMic').textContent='Finish test'
 $('timing').textContent=test?'Local test only. Speak for six seconds.':'Release to finish'
 node.onaudioprocess=e=>{
 if(r!==recording)return
 let data=e.inputBuffer.getChannelData(0).slice()
 r.frames.push(data);volume=Math.min(1,Math.sqrt(data.reduce((a,x)=>a+x*x,0)/data.length)*10)}
 src.connect(node);node.connect(ctx.destination);ctx.resume()
 $('mic').classList.add('hot');phase('LISTENING');$('reply').textContent='Listening on '+(stream.getAudioTracks?.()[0]?.label||'this device')+'.'
 }catch{stream?.getTracks().forEach(t=>t.stop());if(seq===press){held=false;silence();answer('Microphone unavailable. Check permission or type below.',false)}}
}
async function finish(){
 held=false;pHeld=false
 const r=recording;if(!r){silence();if($('phase').textContent==='MIC'){phase('PAUSED');$('reply').textContent='Allow microphone access and hold again.'}return}
 const seq=press;silence();phase('TRANSCRIBING')
 try{
 $('timing').textContent='Processing locally'
 const audio=toWave(r.frames,r.ctx.sampleRate)
 const result=await api('voice',{audio,language:r.language,version:r.version,quality:true})
 if(seq!==press)return
 const {text,ms}=result
 heard(ms)
 if(r.test)return checkSample(audio,result,r.frames)
 if(!text){phase('PAUSED');$('reply').textContent='No speech recognized. Try again.';return}
 if(result.review||prefs.reviewVoice)checkSample(audio,result,r.frames)
 sendTranscript(text,result.review)
 }catch(e){if(seq===press){$('timing').textContent='Hold the mic to retry';answer(e.message,false)}}
}
$('mic').onpointerdown=e=>{if(e.button===0){e.preventDefault();$('mic').setPointerCapture(e.pointerId);listen()}}
$('mic').onpointerup=()=>{if(!pHeld)finish()}
$('mic').onpointercancel=()=>{held=false;interrupt()}
$('mic').onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)listen()}}
$('mic').onkeyup=e=>{if(!pHeld&&[' ','Enter'].includes(e.key))finish()}
function pressToTalk(e){
 if(e.code!=='KeyP'||e.repeat||e.isComposing||e.defaultPrevented||
    e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||held||voiceMuted||state.guest||
    approval||$('memoryDialog').open||!$('blank').hidden)return
 if(e.target?.isContentEditable||e.target?.closest?.('input,textarea,select,[role="textbox"],dialog'))return
 e.preventDefault();listen(true)
}
function releaseToTalk(e){
 if(pHeld&&e.code==='KeyP'){e.preventDefault();finish()}
}
document.addEventListener('keydown',pressToTalk)
document.addEventListener('keyup',releaseToTalk)
window.addEventListener('blur',()=>{if(held){held=false;interrupt()}})
function wave(t){
 const canvas=$('wave'),ctx=canvas.getContext('2d'),w=canvas.width=canvas.clientWidth*2,h=canvas.height=canvas.clientHeight*2
 if(!w)return
 const speed=reduce?0:t/1000,amp=(recording||hands?.started)?.18+volume*.85:talking?.78:activeJob?.58:.42
 const gradient=ctx.createLinearGradient(0,0,w,0)
 gradient.addColorStop(0,'#89fb6800');gradient.addColorStop(.24,'#77f89f');gradient.addColorStop(.53,'#d9ff84');gradient.addColorStop(.77,'#ff9944');gradient.addColorStop(1,'#ff8b4800')
 ctx.strokeStyle=gradient;ctx.globalCompositeOperation='lighter'
 for(let i=0;i<28;i++){
 ctx.lineWidth=i===14?2.6:1.15;ctx.globalAlpha=i===14?.92:.28;ctx.beginPath()
 for(let x=0;x<=w;x+=2){
 let u=x/w,k=i/28,a=Math.sin(u*Math.PI)**1.55
 let y=Math.sin(u*13+2*speed+k*3)*.65+Math.cos(u*22-2*speed-k*4)*.31+Math.sin(k*4+speed)*.27
 ctx.lineTo(x,h*(.5+a*amp*y*.45))}
 ctx.stroke()}
}
wave(0);setInterval(()=>{if(!document.hidden)wave(performance.now())},reduce?500:48)
