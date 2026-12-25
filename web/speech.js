// One queue per reply. Cancel queued sentences and already scheduled PCM together.
let playback=null,outputContext=null,voiceMuted=false
let lastVoiceStatus=''
function voiceStatus(message){
 lastVoiceStatus=message
 $('speakTime').textContent=message
 const display=$('fishStatus')
 if(display)display.textContent=message
}
function previewVoice(){
 if(voiceMuted||prefs.speak===false)return voiceStatus('Unmute NYX and enable Speak replies to preview.')
 if(activeJob||approval||held)return voiceStatus('Finish the current turn before the preview.')
 if(prefs.offline)return voiceStatus('Select Flash to enable Fish Audio.')
 unlockSound();stopAudio()
 queueReply('Hello, NitroCrack. How can I help?',true,performance.now())
}
function unlockSound(){
 if(!window.AudioContext)return
 try{
  if(!outputContext||outputContext.state==='closed')outputContext=new AudioContext()
  if(['suspended','interrupted'].includes(outputContext.state))outputContext.resume().catch(()=>{})
 }catch{}
}
function chirp(){
 unlockSound()
 const ctx=outputContext
 if(!ctx?.createOscillator||voiceMuted)return
 const osc=ctx.createOscillator(),gain=ctx.createGain(),t=ctx.currentTime
 osc.type='sine';osc.frequency.setValueAtTime(910,t);osc.frequency.setValueAtTime(1360,t+.052)
 gain.gain.setValueAtTime(.001,t);gain.gain.linearRampToValueAtTime(.043,t+.01)
 gain.gain.exponentialRampToValueAtTime(.001,t+.12)
 osc.connect(gain);gain.connect(ctx.destination);osc.start(t);osc.stop(t+.13)
}
function cancelSpeech(){
 const q=playback;playback=null
 if(q){
  if(!q.failed)voiceStatus('Speech stopped')
  q.abort?.abort()
  for(const source of q.sources)try{source.stop()}catch{}
 }
 talking=false
}
function audible(q,lead){
 if(q!==playback)return
 talking=true;if(!approval)phase('SPEAKING')
 if(!q.started){
  q.started=true
  voiceStatus(q.began!=null?'First audio '+Math.round(performance.now()-q.began+lead*1000)+' ms':'Playing Fish audio')
 }
}
const speechIssues=new Map(Object.entries({
 key:'Check the Fish Audio key.',access:'Fish denied access.',quota:'Fish Free quota unavailable.',
 limit:'Fish rate limit reached.',timeout:'Fish timed out.',network:'Cannot reach Fish.',
 provider:'Fish service unavailable.',request:'Fish rejected the request.',format:'Incomplete Fish audio.',
 empty:'Fish returned no audio.',text:'Text unsuitable for speech.',output:'Audio paused. Click Test Fish Free.',
 interrupted:'Audio stream interrupted.'
}))
async function* speechBuffers(ctx,text,signal,touch,queue){
  const rate=24000
  let pending=[],size=0,streaming=false,firstPacket,total=0
  const response=await fetch('/speech',{method:'POST',headers:{'Content-Type':'application/json','X-NX':token},
    body:JSON.stringify({text}),signal})
  if(!response.ok){
   let error
   try{error=await response.json()}catch{}
   throw Error(error?.voiceIssue||'provider')
  }
  const reader=response.body.getReader()
  while(!signal.aborted){
   const {value,done}=await reader.read()
   if(signal.aborted)return
   if(!done){
    pending.push(value);size+=value.byteLength
    touch()
    // Measure actual delivery against the audio clock. If the stream is
    // slower than playback, finish buffering this phrase before starting.
    firstPacket??=ctx.currentTime
    total+=value.byteLength
    const seconds=total/(2*rate),elapsed=ctx.currentTime-firstPacket
    if(!streaming&&(seconds<.6||seconds<elapsed*1.15))continue
    // If the network stalls after a fast start, drain the remaining
    // phrase as one clip instead of repeatedly restarting after each read.
    if(streaming&&(ctx.currentTime>=queue.until||size<2*rate*.16))continue
   }
   if(done&&size%2)throw Error('format')
   if(!size)break
   const bytes=new Uint8Array(size)
   let offset=0
   for(const chunk of pending){bytes.set(chunk,offset);offset+=chunk.byteLength}
   size%=2;pending=size?[bytes.slice(-1)]:[]
   const count=bytes.length>>1
   const buffer=ctx.createBuffer(1,count,rate),samples=buffer.getChannelData(0),view=new DataView(bytes.buffer)
   for(let i=0;i<count;i++)samples[i]=view.getInt16(2*i,true)/32768
   yield buffer
   streaming=true
   if(done)break
  }
}
async function fishSentence(q,text){
 unlockSound()
 const ctx=outputContext
 const controller=q.abort=new AbortController()
 let timer,scheduled=false
 // Bound idle time, not the total length of a healthy response.
 const touch=()=>{clearTimeout(timer);timer=setTimeout(()=>controller.abort(),20000)}
 try{
  if(ctx&&['suspended','interrupted'].includes(ctx.state)){
   await Promise.race([ctx.resume(),new Promise(resolve=>{timer=setTimeout(resolve,1500)})])
  }
  if(playback!==q)return
  if(ctx?.state!=='running')throw Error('output')
  touch()
  if(!q.started)voiceStatus('Waiting for Fish audio')
  for await(const buffer of speechBuffers(ctx,text,controller.signal,touch,q)){
   if(q!==playback)return
   const src=ctx.createBufferSource()
   src.buffer=buffer;src.connect(ctx.destination)
   src.onended=()=>{q.sources.delete(src);drain(q)}
   const now=ctx.currentTime,at=q.until>now?q.until:now+.065
   src.start(at);q.sources.add(src);q.until=at+buffer.duration
   if(!scheduled){scheduled=true;audible(q,at-now)}
  }
  if(controller.signal.aborted)throw Error('timeout')
  if(!scheduled)throw Error('empty')
 }catch(err){
  if(q!==playback)return
  const issue=controller.signal.aborted?'timeout':err.message
  const reason=speechIssues.get(issue)||speechIssues.get(scheduled?'interrupted':'network')
  controller.abort();q.failed=true;q.parts.length=0
  voiceStatus(reason+(scheduled?' Audio incomplete.':' Text only.'))
  note($('speakTime').textContent)
 }finally{clearTimeout(timer)}
 q.busy=false
 drain(q)
}
function drain(q){
 if(q.busy||playback!==q)return
 if(!q.failed&&q.parts.length){
  q.busy=true
  // Keep a greeting or several short ready sentences in one synthesis.
  let phrase=q.parts.shift()
  while(q.parts.length&&phrase.length+1+q.parts[0].length<=240)phrase+=' '+q.parts.shift()
  fishSentence(q,phrase)
 }else if(q.final&&!q.sources.size){
  if(!q.failed&&lastVoiceStatus==='Playing Fish audio')voiceStatus('Playback ended')
  playback=null;talking=false;if(!approval)phase('READY');window.followAfterReply?.()
 }
}
const LONGEST=8
function queueReply(text,final,began=null){
 if(voiceMuted||prefs.speak===false||prefs.offline||state.guest||arabic(text)){
  if(playback)cancelSpeech()
  if(final){
   $('speakTime').textContent=voiceMuted?'NYX muted':prefs.speak===false?'Speak replies off':prefs.offline?'Local mode / text only':'Text only'
   window.followAfterReply?.()
  }
  return
 }
 const q=playback??={parts:[],sources:new Set(),busy:false,until:0,began,offset:0,count:0}
 const clean=plainSpeech(text)
 // Only release complete sentences during streaming. Avoid speaking code blocks.
 // Wait for the next word before committing punctuation in a partial number.
 const boundary=/[.!?]+["'”)]*(?=\s)/g
 boundary.lastIndex=q.offset
 while(q.offset<clean.length){
  const match=boundary.exec(clean)
  if(!match&&!final)break
  const end=match?boundary.lastIndex:clean.length
  const part=clean.slice(q.offset,end).trim()
  q.offset=end
  if(!part||q.failed||q.count>=LONGEST)continue
  q.parts.push(part.length<=480?part:'I’ve put the details on screen.')
  // Say that there is more instead of going silent in the middle of an answer.
  if(++q.count===LONGEST&&/\w/.test(clean.slice(end)))q.parts.push('The rest is on the screen.')
 }
 q.final=final
 if(final&&!q.count&&text.trim())q.parts.push('The details are on screen.')
 if(final||clean.length>=60)drain(q)
}
window.speak=text=>queueReply(text,true)
window.isMuted=()=>voiceMuted;window.isSpeaking=()=>talking
