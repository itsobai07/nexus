const token=document.querySelector('meta[name=session]').content, flow=new Flow(),reduce=matchMedia('(prefers-reduced-motion:reduce)').matches
const pages={home:['Overview','grid'],apps:['Apps','layers'],tasks:['Tasks','terminal'],control:['Controls','settings'],activity:['Activity','pulse']}
const shortcuts={'Chrome':'globe','Files':'folder','Downloads':'download','Notepad':'edit','Task Manager':'pulse','Settings':'settings','Lock':'lock'}
let view='home',state={},route='flash',activeJob=null,approval=null,turns=[],events=[],lastSample,tab='',polling=false
let prefs={},saving=Promise.resolve(),lastEmergency=null,pollTimer
const tabId=globalThis.crypto?.randomUUID?.()||String(Math.random())
let talkOnly=false,lastProvider=null,localTurns=[]
function rememberTurn(job,reply){
 if(!job.question||!reply)return
 if(job.selected==='local'){localTurns.push(job.question,reply);localTurns=localTurns.slice(-16);return}
 if(job.screen)reply='[Earlier snapshot] '+reply.slice(0,8000)
 turns.push(job.question,reply);turns=turns.slice(-40)
 lastProvider=job.selected
}

function voiceOptions(){
 $('talkOnly').setAttribute('aria-pressed',String(talkOnly))
 $('reviewVoice').setAttribute('aria-pressed',String(!!prefs.reviewVoice))
}
$('talkOnly').onclick=()=>{
 if(activeJob||approval)interrupt()
 talkOnly=!talkOnly;voiceOptions()
 $('timing').textContent=talkOnly?'Conversation only. Commands paused.':'Commands enabled.'
 setRoute(route)
}
$('reviewVoice').onclick=()=>{
 pref('reviewVoice',!prefs.reviewVoice);voiceOptions()
 $('timing').textContent=prefs.reviewVoice?'Edit the transcript, then press Send.':'Voice sends automatically.'
}
function save(){
 const data={...prefs}
 saving=saving.then(()=>api('preferences',data)).catch(()=>note('Could not save preferences.'))
}
const pref=(key,value)=>{prefs[key]=value;save()}

const metrics=[['cpu','CPU load','chip','%','#bafa80'],['ram','Memory','ram','%','#87dcc0'],['disk','Disk used','disk','%','#ff9a61'],['network','Network','net','KB/s','#a9ceff']]
const traces={}
function el(tag,cls='',text=''){const e=document.createElement(tag);e.className=cls;e.textContent=text;return e}
function btn(label,k,fn,cls=''){let b=el('button',cls);if(k)b.innerHTML=icon(k);b.append(label);b.onclick=fn;b.title=label;return b}
function note(msg){$('log').textContent=msg;events.unshift([new Date().toLocaleTimeString(),msg]);events.length=Math.min(60,events.length);if(view==='activity')renderPage()}
function phase(s){$('phase').textContent=s}
function bubble(who,text){let p=who==='NYX'?rich(text):el('p','',text);p.dir='auto';$('thread').append(el('small','',who),p);$('thread').scrollTop=$('thread').scrollHeight;while($('thread').children.length>88)$('thread').firstChild.remove()}
const FAILED='That did not work. The reason is on the screen.'
// "say" replaces the message when that must stay on the screen.
function answer(msg,voice=true,began=null,say=null){
 msg=String(msg??'Done.')
 $('reply').textContent=summary(msg);phase('READY');bubble('NYX',msg)
 if(voice&&window.speak)queueReply(say||msg,true,began)
 else window.followAfterReply?.()
}
function expand(value){$('expand').setAttribute('aria-expanded',String(value));$('expand').setAttribute('aria-label',value?'Collapse assistant':'Expand assistant');$('expand').title=value?'Collapse assistant':'Expand assistant';$('dock').classList.toggle('expanded',value);$('thread').hidden=!value;$('thread').scrollTop=$('thread').scrollHeight}
$('expand').onclick=()=>expand($('thread').hidden)
$('fresh').onclick=()=>{
 interrupt(false,true);turns=[];localTurns=[];lastProvider=null
 $('thread').replaceChildren();$('prompt').value=''
 $('reply').textContent='New conversation.';phase('READY')
}
const DESCRIBE='Describe what is on this screen in two short sentences.'
async function captureOnce(){
 if(approval||activeJob||held||state.guest)return answer('Finish the current turn before choosing a snapshot on Windows.',false)
 if(!navigator.mediaDevices?.getDisplayMedia)return answer('Screen selection needs a supported browser such as Edge or Chrome.',false)
 linkFrame(null);disarm();stopAudio()
 const id=flow.next(),video=el('video'),canvas=el('canvas')
 let stream,timer
 try{
  stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false})
  if(!flow.valid(id))return
  video.muted=true;video.srcObject=stream
  await Promise.race([video.play(),new Promise((_,reject)=>{timer=setTimeout(reject,5000)})])
  if(!flow.valid(id))return
  const image=scaleSnapshot(video,canvas)
  const text=$('prompt').value.trim()||DESCRIBE
  if(prefs.offline||route==='local')run('screen_text',image)
  else run('cloud',{text,image,provider:'nvidia'})
 }catch{
  if(flow.valid(id))answer('No snapshot sent. Select a smaller window or try again.',false)
 }finally{
  clearTimeout(timer);stream?.getTracks().forEach(track=>track.stop());video.srcObject=null
 }
}
function scaleSnapshot(video,canvas){
 if(!video.videoWidth||!video.videoHeight)throw Error()
 let scale=Math.min(1,1600/Math.max(video.videoWidth,video.videoHeight))
 for(let i=0;i<9;i++,scale*=.8){
  canvas.width=Math.round(video.videoWidth*scale);canvas.height=Math.round(video.videoHeight*scale)
  canvas.getContext('2d').drawImage(video,0,0,canvas.width,canvas.height)
  const data=canvas.toDataURL('image/png')
  if(data.length<=600000&&data.startsWith('data:image/png;base64,'))return data
 }
 throw Error()
}
let linkedFrame=null,frameExpiry
function linkFrame(frame){
 clearTimeout(frameExpiry)
 linkedFrame=frame?{id:frame.frameId,image:frame.image,count:frame.count}:null
 if(frame)frameExpiry=setTimeout(()=>linkFrame(null),120000)
 else if(approval?.frameId){$('approve').disabled=true;hideDialog()}
}
$('snapshot').onclick=()=>{
 if(approval||activeJob||held||state.guest)return answer('Finish the current turn before sharing a snapshot.',false)
 const windows=(state.apps||[]).filter(w=>w.canArrange&&!w.hung&&w.state!=='minimized')
 if(!windows.length)return captureOnce()
 disarm();stopAudio()
 const picker=$('frameWindow')
 picker.replaceChildren()
 for(const w of windows)picker.add(new Option(w.name+' / '+w.title,w.id))
 $('framePicker').showModal()
}
$('frameCancel').onclick=()=>$('framePicker').close()
$('frameOther').onclick=()=>{$('framePicker').close();captureOnce()}
$('frameCapture').onclick=()=>{
 const row=state.apps?.find(w=>w.id===$('frameWindow').value)
 $('framePicker').close()
 if(!row)return answer('That window closed. Choose another window.',false)
 linkFrame(null)
 run('window_frame',{id:row.id,title:row.title})
}
$('keepLocal').onclick=()=>{
 if(linkedFrame&&approval?.preview?.image===linkedFrame.image)run('snapshot_local',linkedFrame.id)
}
function previewFrame(frame){
 linkFrame(frame)
 const prompt=$('prompt').value.trim()
 if(!talkOnly&&/^(?:nyx[, ]+)?(?:(?:can|could|would|will) you )?(?:please )?(?:press|click|tap|hit|select|activate|fill|type|paste)\b/i.test(prompt)){
  submit(prompt);return
 }
 if(prefs.offline||route==='local')return run('screen_text',frame.image)
 const text=prompt||DESCRIBE
 return run('cloud',{text,image:frame.image,provider:'nvidia'})
}
async function api(op,b={}){
 const r=await fetch('/'+op,{method:'POST',headers:{'X-NX':token,'Content-Type':'application/json'},body:JSON.stringify(b),signal:AbortSignal.timeout(op==='confirm'?65000:32000)})
 const result=await r.json()
 if(!r.ok||result.error)throw Error(result.error||'Request refused.')
 return result
}
function hideDialog(){approval=null;$('reviewRows').replaceChildren();$('reviewFolder').textContent='';$('approval').close();$('preview').textContent='';$('image').removeAttribute('src')}
let retrySnapshot=null,retryTimer,retryBox
function reviewFrame(frame,provider){
 if(!frame?.image||state.guest||prefs.offline||route==='local')return
 return run('cloud',{image:frame.image,text:frame.text,provider})
}
$('localRead').onclick=()=>{
 if(approval?.kind==='cloud'&&approval.preview?.image&&!state.guest)run('screen_text',approval.preview.image)
}
$('swapVision').onclick=()=>{
 if(approval?.kind==='cloud')reviewFrame(approval.preview,approval.preview?.provider==='flash'?'nvidia':'flash')
}
function offerSnapshotRetry(snapshot,delay){
 if(!snapshot||!delay||state.guest)return
 clearSnapshotRetry()
 retryBox=el('div','snapshotOptions')
 retrySnapshot=snapshot
 const local=btn('Read text locally','',()=>{
  if(retrySnapshot&&!state.guest&&!local.disabled)run('screen_text',retrySnapshot.image)
 })
 local.id='retryLocal'
 const flash=btn('Review with Flash','',()=>{if(!flash.disabled)reviewFrame(retrySnapshot,'flash')},'green')
 flash.id='retryFlash'
 retryBox.append(local)
 if(!prefs.offline&&route!=='local')retryBox.append(flash)
 const retry=btn('Review snapshot again','',()=>{
  if(!retry.disabled)reviewFrame(retrySnapshot,'nvidia')
 })
 retry.id='retrySnapshot'
 if(delay<120&&!prefs.offline&&route!=='local')retryBox.append(retry)
 const start=performance.now()
 function update(){
  const elapsed=(performance.now()-start)/1000
  if(elapsed>=120){clearSnapshotRetry();return}
  retry.disabled=elapsed<delay
  retry.textContent=retry.disabled?'Super VL in '+Math.ceil(delay-elapsed)+'s':'Review with Super VL'
 }
 $('thread').append(retryBox);expand(true);update();retryTimer=setInterval(update,500)
}
function clearSnapshotRetry(){
 clearInterval(retryTimer);retrySnapshot=null
 if(retryBox){
  for(const button of retryBox.children){button.disabled=true;button.onclick=null}
  retryBox.remove?.();retryBox=null
 }
}
let fileChoices=[]
function clearFileChoices(){
 clearSnapshotRetry()
 for(const b of fileChoices)b.disabled=true
 fileChoices=[]
}
function chooseFile(options,purpose='review'){
 const thread=$('thread'),box=el('div','fileChoices')
 box.append(el('small','','Choose one to '+purpose+'. You can also type its number.'))
 for(const [i,item] of options.entries()){
  const b=el('button','fileOption')
  b.append(el('span','',String(i+1)),el('span','',item.path+(item.note?'  ('+item.note+')':'')))
  b.onclick=()=>run('choose_file',item.id)
  box.append(b);fileChoices.push(b)
 }
 thread.append(box);expand(true)
 thread.scrollTop=box.offsetTop-thread.offsetTop
}
let activeWatch=null,watchTimer,watchMessage=''
function startWatch(id){
 clearTimeout(watchTimer);activeWatch=id;watchMessage=''
 if(id)watchTimer=setTimeout(()=>pollWatch(id),3500)
}
async function pollWatch(id){
 if(!id||activeWatch!==id)return
 try{
  const r=await api('watch',{id,tab:tabId})
  if(id!==activeWatch)return
  if(r.done||r.message!==watchMessage){
   watchMessage=r.message
   if(!r.done&&r.message.startsWith('Watching setup. Progress ')){
    if(!activeJob&&!approval&&!held&&!window.isSpeaking?.()&&$('reply').textContent.startsWith('Watching '))$('reply').textContent=r.message
   }else if(r.done||!r.message.startsWith('Watching')){
    bubble('NYX',r.message)
    if(!activeJob&&!approval&&!held&&!window.isSpeaking?.())$('reply').textContent=r.message
   }
  }
  if(r.done)startWatch(null)
  else watchTimer=setTimeout(()=>pollWatch(id),3500)
 }catch{
  if(activeWatch!==id)return
  startWatch(null);bubble('NYX','Monitoring stopped. Completion unverified.')
 }
}
function interrupt(paused=false,fresh=false){
 if(!paused){startWatch(null);linkFrame(null);if($('framePicker').open)$('framePicker').close()}
 clearFileChoices()
 if(!paused)trackedPlan=null
 $('timing').textContent='Hold the mic to talk'
 window.disarm?.();flow.cancel();activeJob=null;window.stopAudio?.();hideDialog();phase(paused?'PAUSED':'STOPPED');$('reply').textContent=paused?'Paused. Hold MIC to redirect.':'Stopped.'
 return api('cancel',{startingMic:paused,fresh}).catch(()=>{})
}
$('stop').onclick=()=>interrupt()
$('undo').onclick=()=>{if(!approval&&!state.guest)run('text','undo')}
// Cancel answers one question. Stop ends everything.
let declined=null,lastAsk=null
function decline(){
 if(!approval)return
 const id=declined=approval.id
 hideDialog();answer('Cancelled. Nothing was done.',false)
 return api('deny',{id,tab:tabId}).catch(()=>{})
}
$('deny').onclick=decline
function requestExpired(){
 const again=lastAsk?.id===approval.id?lastAsk:null
 hideDialog();answer('That request expired after 60 seconds. Nothing was done.',false)
 if(!again)return
 const box=el('div','fileChoices'),b=btn('Ask again','',()=>run(again.kind,again.value,false,again.selected))
 box.append(b);fileChoices.push(b);$('thread').append(box);expand(true)
}
$('approval').oncancel=e=>{e.preventDefault();interrupt()}
document.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();interrupt();expand(false)}})
function review(p){
 if(approval?.id===p.id)return
 const replaced=!!approval&&$('approval').open
 approval=p;phase('REVIEW')
 const d=p.details||{}
 const buttons={indexed:'Open app',site:'Open site',close:'Request close',force:'Force quit',volume:'Set volume',cloud:'Send now',draft:'Insert draft',lock:'Lock Windows',disconnect:'Disconnect',reconnect:'Reconnect',vault:'Lock vault'}
 const hints={site:'This opens the address in your browser.',indexed:'Windows will open the app using this registered shortcut or path.',close:'Check for unsaved work before closing this window.',force:'This will end the process. Unsaved changes may be lost.',cloud:'Only approve if you want to share the content below with this provider.',draft:'This text will go into a new Notepad window.',volume:'This changes the volume on your Windows device.'}
 $('reviewScope').textContent=d.scope||(p.kind==='cloud'?'Share with AI':'Windows')
 $('question').textContent=p.title
 $('reviewNote').textContent=d.explanation||hints[p.kind]||'Cancel to leave everything as it is.'
 $('approve').textContent=d.button||buttons[p.kind]||'Approve'
 $('approve').className=(d.warning||['close','force','cloud','disconnect'].includes(p.kind))?'orange':'green'
 const folder=$('reviewFolder'),rows=$('reviewRows')
 folder.replaceChildren()
 folder.hidden=!d.folder
 if(d.folder)folder.append(el('small','','Current folder'),el('div','',d.folder))
 rows.replaceChildren()
 function line(label,value,header=false){
  const row=el('div',header?'reviewLine reviewHead':'reviewLine')
  row.append(el('span','',header||d.columns?label:label+': '),el('span','',value))
  rows.append(row)
 }
 rows.className=d.columns?'destinations':'properties'
 if(d.columns)line(...d.columns,true)
 for(const item of d.rows||[])line(item.label,item.value)
 rows.hidden=!d.rows?.length
 $('reviewBody').scrollTop=0
 $('preview').hidden=(!!d.rows&&p.kind!=='interaction')||!p.preview
 const history=p.preview?.history||[]
 $('preview').textContent=history.length?p.preview.text+'\n\nIncluded conversation\n'+history.map((t,i)=>(i%2?'NYX  ':'You  ')+t).join('\n\n'):p.preview?.text??p.preview??''
 const frame=p.kind==='cloud'&&p.preview?.image
 $('localRead').hidden=!frame||state.guest
 $('swapVision').hidden=!frame||state.guest||prefs.offline||route==='local'
 if(frame)$('swapVision').textContent=p.preview.provider==='flash'?'Review with Super VL':'Review with Flash'
 const linked=frame&&linkedFrame?.image===frame
 $('keepLocal').hidden=!linked||!linkedFrame.count||talkOnly
 if(linked)$('reviewNote').textContent+=linkedFrame.count?' For two minutes you can click a button or fill an empty field.':' No accessible controls found. View only.'
 const marked=p.kind==='interaction'&&p.frameId&&p.frameId===linkedFrame?.id&&p.frameBox
 $('approve').disabled=!!p.frameId&&!marked
 if($('approve').disabled)$('reviewNote').textContent='This preview expired. Cancel and capture the window again.'
 $('frameMarker').hidden=!marked
 if(marked){
  const [x,y,w,h]=p.frameBox
  Object.assign($('frameMarker').style,{left:x+'%',top:y+'%',width:w+'%',height:h+'%'})
 }
 const image=marked?linkedFrame.image:frame
 $('frameView').hidden=$('image').hidden=!image
 if(image)$('image').src=image
 // A different request just took this one's place. Do not let the same click approve it.
 if(replaced){
  const ready=!$('approve').disabled
  $('approve').disabled=true
  setTimeout(()=>{if(approval?.id===p.id&&ready)$('approve').disabled=false},900)
 }
 if(!$('approval').open)$('approval').showModal()
 $('deny').focus()
}
// Every reply is shown here, whether NYX understood the sentence itself or the AI chose the action.
const canSpeak=()=>!voiceMuted&&prefs.speak!==false&&!prefs.offline&&!state.guest
// Open the voice connection while the user is still typing or talking. No text is sent.
let warmed=-Infinity
function warmVoice(){
 if(!canSpeak()||performance.now()-warmed<30000)return
 warmed=performance.now();api('warm',{}).catch(()=>{})
}
$('prompt').oninput=warmVoice
function showSection(r){
 if(r.section){switchApps(r.section,r.report);if((r.hung||r.cpu)&&$('processSort')){$('processSort').value=r.hung?'hung':'cpu';$('processSort').onchange()}}
}
function showPlan(plan,quiet){
 trackedPlan=plan.id;shownStep=-1;planQuiet=quiet
 // One quick step answers in place. Searches and longer tasks open Tasks.
 if(plan.steps.length>1||/^find/.test(plan.steps[0].action)){planDraft=[];show('tasks')}
 updatePlan(plan)
}
function showReply(r,quiet,t){
 if(r.private)$('speakTime').textContent='Details on screen only'
 answer(r.message,!quiet&&(!r.private||!!r.say),t,r.say)
 if(r.watchStopped)startWatch(null)
 if(r.watch)startWatch(r.watch)
 if(r.localText){
  const block=el('div','localResult')
  block.append(el('small','',r.inspection?'LOCAL WINDOW':'LOCAL TEXT / CHECK NUMBERS AGAINST THE ORIGINAL'),el('pre','',r.localText))
  $('thread').append(block);expand(true)
  $('thread').scrollTop=block.offsetTop
 }
 if(r.choices?.length)chooseFile(r.choices,r.purpose)
 offerChoices(r)
 if(r.suggest){
  const box=el('div','fileChoices')
  for(const [label,go] of [['Yes',()=>submit(r.suggest)],['No',()=>{clearFileChoices();$('reply').textContent='Okay. Try saying it another way.'}]]){const b=btn(label,'',go);fileChoices.push(b);box.append(b)}
  $('thread').append(box);expand(true)
 }
}
async function run(kind,value,confirm=false,selected='local'){
 clearFileChoices()
 if(typeof hands!=='undefined'&&hands){hands.generation++;clearClip(hands);hands.mode='waiting'}
 const quiet=arabic(confirm?approval?.preview?.text||'':typeof value==='string'?value:'')
 const snapshot=confirm&&approval?.kind==='cloud'&&approval.preview?.image?approval.preview:null
 const question=confirm?(approval?.kind==='cloud'?approval.preview?.text:null):kind==='text'?value:null
 if(confirm)selected=approval?.preview?.provider||(kind==='cloud'?'nvidia':'local')
 let id=flow.next(),t=performance.now()
 if(latestPlan?.done!==false)trackedPlan=null
 activeJob=null;window.stopAudio?.()
 $('speakTime').textContent=$('thinkTime').textContent=''
 if(approval)hideDialog()
 phase(confirm||kind!=='text'?'EXECUTING':'CHECKING');$('reply').textContent=confirm?'Applying approval…':'Checking request…'
 // Writing a longer text takes some seconds. Say so instead of looking stuck.
 const slow=setTimeout(()=>{if(flow.valid(id))$('reply').textContent='Working on it. This can take a few seconds…'},2500)
 try{
 const r=await api(confirm?'confirm':'command',confirm?{id:value,tab:tabId}:{kind,value,tab:tabId,frameId:kind==='text'?linkedFrame?.id:undefined,talkOnly,drive:prefs.drive,route:selected,previousProvider:selected==='local'?null:lastProvider,history:selected==='local'?localTurns.slice():turns.slice()})
 if(!flow.valid(id))return
 flow.next();id=flow.seq
 if(r.localTarget)linkFrame(null)
 if(r.frameId&&kind==='window_frame')return previewFrame(r)
 showSection(r)
 if(r.pending){lastAsk=confirm?null:{id:r.pending.id,kind,value,selected};review(r.pending);if(r.say&&!quiet&&kind==='text')queueReply(r.say,true,t);return}
 if(r.plan)return showPlan(r.plan,quiet)
 if(r.job){
  // The image request contains no history. Retain ordinary DeepSeek chat locally.
  // Drop the prior frame and its follow-ups, and never silently import NVIDIA text.
  if(snapshot){
   const frameAt=turns.findIndex((line,i)=>i%2===1&&line.startsWith('[Earlier snapshot] '))
   turns=lastProvider==='nvidia'?[]:turns.slice(0,frameAt<0?turns.length:frameAt-1)
   if(!turns.length)lastProvider=null
  }
  activeJob={id:r.job,t,snapshot,version:r.version,flow:id,question,selected,quiet,screen:!!snapshot}
  phase('THINKING');$('reply').textContent='Waiting for '+routes[selected]+'…'
  expand(true)
  clearTimeout(pollTimer);poll();return
 }
 const elapsed=Math.round(performance.now()-t)+' ms'
 $('thinkTime').textContent='Local '+elapsed
 showReply(r,quiet,t)
 note((confirm?'Approved':kind)+' • '+elapsed)
 }catch(err){if(flow.valid(id)){
  const msg=kind==='window_frame'&&!/runs as administrator/.test(err.message)?'Window capture unavailable. Restore it and try again, or use Screen or tab for viewing.':err.message
  answer(msg,!quiet,t,FAILED);note(msg)
 }}finally{clearTimeout(slow)}
}
$('approve').onclick=()=>{
 if(!approval||$('approve').disabled)return
 const linked=approval.frameId
 run(approval.kind,approval.id,true)
 if(linked)linkFrame(null)
}
const routes={flash:'Flash',pro:'Pro',nvidia:'Super VL',local:'Local'}
function setRoute(next){
 route=next
 $('snapshot').textContent=next==='local'?'Read screen text':'Share snapshot'
 $('route').classList.toggle('cloud',route!=='local')
 $('route').value=next
 voiceOptions()
 if(talkOnly){$('prompt').placeholder='Talk only · '+routes[route]+' · Commands paused';return}
 $('prompt').placeholder=route==='local'?'Offline · commands or Qwen':route==='flash'?'Ask NYX · conversation via DeepSeek Flash':'Preview before sending to '+routes[route]
}
function offerChoices(r){
 if(r.appChoices?.length||r.windowChoices?.length){
  const box=el('div','fileChoices')
  let number=0
  for(const item of r.appChoices||r.windowChoices){
   number++
   const b=r.appChoices?btn(item.name+'  /  '+item.source,'',()=>run('indexed',item.id)):
    btn(number+'.  '+item.action+'  /  '+item.title+'  /  PID '+item.pid,'',()=>run(item.action,item.id))
   b.style.whiteSpace='normal';b.style.height='auto';b.style.padding='12px'
   fileChoices.push(b);box.append(b)
  }
  $('thread').append(box);expand(true)
 }
}
async function resolveAction(job){
 phase('EXECUTING')
 $('reply').textContent='Checking the Windows request.'
 try{
  const r=await api('resolve',{id:job.id,tab:tabId})
  if(!flow.valid(job.flow))return
  if(r.localTarget)linkFrame(null)
  showSection(r)
  if(r.pending){lastAsk=null;review(r.pending);if(r.say&&!job.quiet)queueReply(r.say,true,job.t);return}
  if(r.plan)return showPlan(r.plan,job.quiet)
  if(job.question&&route==='flash'&&!r.private&&r.message){
   rememberTurn(job,r.message)
  }
  showReply(r,job.quiet,job.t)
 }catch(error){
  if(flow.valid(job.flow))answer(error.message,!job.quiet,job.t,FAILED)
 }
}
$('route').onchange=()=>{
 if(activeJob||approval||playback)interrupt()
 setRoute($('route').value);$('route').blur?.()
 prefs.route=route;pref('offline',route==='local')
}
async function runRoutine(){
 if(!prefs.routine?.length)return answer('Choose apps for My routine in Controls.',false)
 const id=flow.next()
 window.stopAudio?.();activeJob=null
 for(let name of prefs.routine){
    if(!flow.valid(id))return
    phase('OPENING');$('reply').textContent=name
    try{const r=await api('command',{kind:'launch',value:name})
    if(!flow.valid(id))return
    note(r.message);$('reply').textContent=r.message}
    catch(e){if(flow.valid(id))answer(e.message,false);return}
 }
 phase('READY')
}
const STOP_ONLY=/^(?:(?:(?:hey )?nyx[, ]+)?(?:(?:ok|okay|no|please|wait)[, ]+)*(?:stop|cancel|abort|halt|deny|enough|never ?mind|nvm)(?:[, ]+(?:it|that|this|now|please|pls|everything|all|nyx|the (?:task|plan|action)))*[.!]*|(?:توقف|توقّف|إلغاء|الغاء)[.!]*)$/i
function submit(text){
 if(!text)return
 $('prompt').value=''
 if(STOP_ONLY.test(text))return interrupt()
 bubble('YOU',text)
 if(!talkOnly&&/^run my routine[.!]?$/i.test(text))return runRoutine()
 const selected=route
 run('text',text,false,selected)
}
$('compose').onsubmit=e=>{e.preventDefault();unlockSound();$('hearTime').textContent='';submit($('prompt').value.trim())}
function command(n){if(n==='Lock')run('lock','');else run('launch',n)}
$('switchApp').onclick=async()=>{
 if(state.guest||approval)return
 try{
  const result=await api('toggle')
  if(!result.ok)answer(result.message,false)
 }catch(e){answer(e.message,false)}
}
$('terminal').onclick=()=>command('Terminal')
$('kali').onclick=()=>command('Kali')
$('settings').onclick=()=>show('control')
$('all').onclick=()=>show('apps')
for(const [id,[label,k]] of Object.entries(pages))$('nav').append(btn(label,k,()=>show(id)))
for(const [name,k] of Object.entries(shortcuts))$('shortcuts').append(btn(name,k,()=>command(name)))
for(const [id,name,k,unit,color] of metrics){
 traces[id]=[]
 let node=el('div','metric');node.style.setProperty('--tone',color)
 node.innerHTML='<div>'+icon(k)+name+'</div><strong id="'+id+'">—</strong><small>'+unit+'</small><canvas id="graph-'+id+'"></canvas>'
 $('metrics').append(node)
}
function graph(id,color){
 let cvs=$('graph-'+id),ctx=cvs.getContext('2d'),pts=traces[id],w=cvs.width=cvs.clientWidth*2,h=cvs.height=cvs.clientHeight*2
 if(!w||!pts.length)return
 let hi=id==='network'?Math.max(1,...pts):100
 ctx.strokeStyle=color+'27';ctx.lineWidth=1
 for(let x=0;x<w;x+=12){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}
 const y=v=>h-7-(h-14)*v/hi,dx=w/36
 let x0=w-(pts.length-1)*dx-4
 ctx.beginPath();pts.forEach((v,i)=>ctx.lineTo(x0+i*dx,y(v)))
 ctx.lineWidth=3;ctx.strokeStyle=color;ctx.stroke()
 let g=ctx.createLinearGradient(0,0,0,h);g.addColorStop(0,color+'59');g.addColorStop(1,color+'00')
 ctx.lineTo(w,h);ctx.lineTo(x0,h);ctx.fillStyle=g;ctx.fill()
 ctx.beginPath();ctx.arc(w-4,y(pts.at(-1)),4,0,Math.PI*2);ctx.fillStyle=color;ctx.fill()
}
let signature=''
function appRows(container,full=false){
 let list=state.apps||[],readonly=!list.length
 if(readonly)list=(state.top||[]).map(([mb,name])=>({name,mb}))
 const filter=full?$('filter').value.toLowerCase():''
 if(!full){
 const sig=JSON.stringify(list)
 if(sig===signature)return
 signature=sig;$('count').textContent=state.apps?.length??'—'
 }
 const body=el('div')
 if(readonly)body.append(el('div','caption','NO VISIBLE WINDOWS  /  '+(list.length?'TOP PROCESSES · READ ONLY':'OPEN START.CMD IN YOUR WINDOWS SESSION')))
 for(const a of list.filter(x=>(x.name+' '+(x.title||'')+' '+x.pid).toLowerCase().includes(filter))){
 let r=el('div','row'),badge=el('span','badge'),n=a.name.toLowerCase()
 let pair=/chrome|edge|firefox/.test(n)?['globe','#87c9ff']:/code|terminal|python/.test(n)?['terminal','#ffaf74']:/explorer/.test(n)?['folder','#ffe090']:/vmware/.test(n)?['layers','#b496ff']:['grid','#aceb94']
 badge.style.setProperty('--c',pair[1]);badge.innerHTML=icon(pair[0])
 r.append(badge,el('strong','',full&&a.title?a.name+'  /  '+a.title:a.name))
 if(full){
  r.title=a.title||a.name
  if(a.hung)r.append(el('small','warn','Not responding'))
  else if(a.state)r.append(el('small',a.active?'live':'',a.active?'Active':a.state))
 }
 if(a.pid)r.append(el('small','','PID '+a.pid))
 r.append(el('span','mem',a.mb==null?'—':a.mb+' MB'))
 if(a.pid){
 const act=k=>run(k,a.id)
 if(full){r.append(btn('Focus','',()=>act('focus'),'link'))
 if(a.canArrange&&!state.guest){
   for(const [key,label] of [['minimize','Minimize'],['restore','Restore'],['maximize','Maximize']])r.append(btn(label,'',()=>act(key),'link'))
 }
 if(a.canClose??a.end)r.append(btn('Close','',()=>act('close')))
 if(a.end&&state.forceReady?.includes(a.id))r.append(btn('Force quit','',()=>act('force')))}
 else r.append(btn('','dots',()=>{switchApps('windows');$('filter').value=String(a.pid);appRows($('full'),true)},'dots'))
 }
 body.append(r)
 }
 container.replaceChildren(body)
}
let trackedPlan=null,latestPlan=null,planDraft=[],shownStep=-1
function renderSteps(){
 const list=$('planSteps')
 if(view!=='tasks'||!list||!latestPlan)return
 list.replaceChildren()
 if(latestPlan.report)list.append(el('p','',latestPlan.report))
 for(const [i,row] of latestPlan.steps.entries()){
  const line=el('div','step '+row.state)
  line.append(el('small','',String(i+1).padStart(2,'0')+' / '+row.state.toUpperCase()),el('strong','',row.label))
  if(row.paths?.length){
   const paths=el('div','detail')
   const plan=latestPlan.id
   for(const [j,path] of row.paths.entries()){
    const result=el('div','matchPath')
    const folder=row.action==='find_folder'
    result.append(el('span','',(j+1)+'. '+path),btn(folder?'Open folder':'Review removal','',
     ()=>run(folder?'open_folder_match':'review_match',{plan,step:i,index:j})))
    if(folder)result.append(btn('Organize','',()=>run('organize_match',{plan,step:i,index:j})))
    paths.append(result)
   }
   line.append(paths)
  }else if(row.detail)line.append(el('div','detail',row.detail))
  list.append(line)
 }
}
function updatePlan(plan){
 if(!plan||(trackedPlan&&plan.id!==trackedPlan))return
 if(JSON.stringify(latestPlan)!==JSON.stringify(plan)){latestPlan=plan;renderSteps()}
 if(!trackedPlan)return
 const running=plan.steps.findIndex(step=>step.state==='running')
 if(!plan.done){
  // Write each step once, so an answer given during the task stays readable.
  if(running===-1||running===shownStep)return
  shownStep=running;phase('EXECUTING')
  $('reply').textContent='Step '+(running+1)+' of '+plan.steps.length+' / '+plan.steps[running].label
  return
 }
 trackedPlan=null
 const completed=plan.steps.filter(s=>s.state==='done').length
 const failed=plan.steps.find(s=>s.state==='failed')
 note('Tasks / '+completed+' of '+plan.steps.length+' completed')
 const result=plan.outcome||failed?.detail||plan.steps.map(s=>s.detail).filter(Boolean).join(' ')||'Check Tasks for individual results.'
 // The outcome can name files, so only a short line is spoken.
 answer(result,!planQuiet,null,failed?FAILED:plan.steps.some(s=>/^find/.test(s.action))?'The results are on the screen.':'Done.')
}
let planQuiet=false
function mountTasks(w){
 if(state.guest){w.append(el('p','','Use the Windows panel to manage tasks.'));return}
 const list=el('div'),draft=el('div'),bar=el('div','taskbar'),select=el('select'),input=el('input'),hint=el('small')
 list.id='planSteps';list.setAttribute('aria-live','polite')
 select.id='planAction';select.setAttribute('aria-label','Action')
 input.id='planTarget';input.setAttribute('aria-label','Step details')
 let features=[]
 const selected=()=>features.find(f=>f.action===select.value)
 function sync(){
  const item=selected()
  input.placeholder=item?.hint||'No details required'
  input.disabled=!item?.hint
  input.maxLength=item?.action==='draft'?1200:240
  input.value='';hint.textContent=item?.action==='organize_downloads'?'Real Downloads folder. Preview before moving.':''
 }
 function draw(){
  draft.replaceChildren()
  for(const [i,s] of planDraft.entries()){
   const row=el('div','taskbar')
   row.append(el('span','', (i+1)+'. '+(features.find(f=>f.action===s.action)?.label||s.action)+(s.target?' / '+s.target:'')),
    btn('Remove','',()=>{planDraft.splice(i,1);draw()},'link'))
   draft.append(row)
  }
  add.disabled=!selected()||planDraft.length>=8||planDraft.some(s=>s.action.endsWith('_downloads')||s.action==='organize_folder')
  reviewPlan.disabled=!planDraft.length
  hint.textContent=planDraft.length+' / 8 steps'
 }
 const add=btn('Add step','',()=>{
  const item=selected()
  if(!item||planDraft.length>=8)return
  if((item.action.endsWith('_downloads')||item.action==='organize_folder')&&planDraft.length){hint.textContent='Review folders separately.';return}
  if(item.hint&&!input.value.trim()){hint.textContent=item.hint;input.focus();return}
  planDraft.push({action:item.action,target:item.hint?input.value.trim():''})
  input.value='';draw()
 })
 const reviewPlan=btn('Review steps','',()=>run('plan',planDraft))
 add.id='addStep';reviewPlan.id='reviewPlan'
 select.onchange=sync
 input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();add.click()}}
 bar.append(select,input,add)
 w.append(el('h2','','Tasks'),el('p','','Build up to eight steps or type a request to NYX. A failed step stops the queue.'),
  bar,draft,hint,reviewPlan,el('h2','','Latest run'),list)
 draw();renderSteps()
 api('features').then(r=>{
  features=r.actions||[]
  for(const f of features)select.add(new Option(f.label,f.action))
  if(features.length)select.value=features[0].action
  sync();draw()
 }).catch(()=>{hint.textContent='Could not load available actions.'})
}
let appsView='windows',monitorCache=null,monitorBusy=false,monitorNext=0
function monitorPanel(container,viewName){
 const services=viewName==='services'
 const field=el('input'),sort=el('select'),line=el('div','processTools'),status=el('p','processStatus'),grid=el('div','processGrid')
 field.id='processFilter';grid.id='processGrid';status.id='processStatus'
 field.placeholder=services?'Service name or PID':'Process, PID or service'
 field.setAttribute('aria-label',field.placeholder)
 sort.setAttribute('aria-label',services?'Status':'Sort processes')
 for(const [key,name] of (services?[['all','All states'],['Running','Running'],['Stopped','Stopped']]:
  [['tree','Process tree'],['app','Usage by app'],['cpu','Highest CPU'],['mb','Most memory'],['hung','Unresponsive']]))sort.add(new Option(name,key))
 sort.value=services?'all':'tree'
 sort.id='processSort'
 line.append(field,sort,btn('Refresh','',()=>refreshMonitor(true)))
 container.append(line,status,grid)
 function draw(){
  if(!monitorCache){status.textContent='Reading Windows data...';return}
  const {processes,services:items,errors}=monitorCache
  const byPid=new Map(processes.map(x=>[x.pid,x]))
  const serviceNames=new Map()
  for(const item of items)if(item.pid)serviceNames.set(item.pid,[...(serviceNames.get(item.pid)||[]),item.name])
  const filter=field.value.trim().toLowerCase()
  const match=(...words)=>words.join(' ').toLowerCase().includes(filter)
  let rows=services?items.filter(s=>(sort.value==='all'||s.state===sort.value)&&match(s.name,s.display,s.pid)):
   processes.filter(p=>match(p.name,p.pid,...(serviceNames.get(p.pid)||[]))&&(sort.value!=='hung'||p.hung))
  if(!services&&sort.value==='app'){
   const groups=new Map()
   for(const p of rows){
    const key=p.name.toLowerCase()
    const g=groups.get(key)||{name:p.name,threads:0,windows:0,hung:0,cpu:0,mb:0,pid:0}
    g.pid++
    for(const k of ['threads','windows','hung','cpu','mb'])g[k]=g[k]==null||p[k]==null?null:g[k]+p[k]
    groups.set(key,g)
   }
   rows=[...groups.values()].sort((a,b)=>(b.mb??-1)-(a.mb??-1))
   for(const g of rows)if(g.cpu!=null)g.cpu=Math.round(g.cpu*10)/10
  }
  if(!services&&['cpu','mb'].includes(sort.value))rows.sort((a,b)=>(b[sort.value]??-1)-(a[sort.value]??-1))
  const info=services?'Read only. Service status refreshes every six seconds.':'Read only. CPU updates every two seconds. A dash means unavailable or still measuring.'
  const error=errors.find(e=>e.includes(services?'service':'process'))
  status.textContent=error||(!services&&sort.value==='app'?rows.length+' executable groups. Totals cover matching processes. A dash means incomplete data.':rows.length+' of '+(services?items:processes).length+' visible  /  '+info)
  status.classList.toggle('warn',!!error)
  const table=el('table','procTable'),header=el('tr')
  for(const col of services?['Service','State','PID','Host process']:['Process',sort.value==='app'?'Processes':'PID','CPU','RAM','Threads','Windows'])header.append(el('th','',col))
  const head=el('thead'),body=el('tbody')
  head.append(header);table.append(head,body)
  for(const row of rows){
   const tr=el('tr'),name=el('td','procName')
   if(services){
    name.append(el('strong','',row.display),el('small','',row.name))
    tr.append(name,el('td',row.state==='Running'?'live':'',row.state),el('td','',row.pid||'-'),el('td','',byPid.get(row.pid)?.name||'-'))
   }else{
    if(sort.value==='tree'&&!filter)name.style.paddingLeft=(12+Math.min(9,row.depth)*16)+'px'
    const prefix=sort.value==='tree'&&!filter&&row.depth?'\u2514 ':''
    name.append(el('strong','',prefix+row.name))
    const host=sort.value==='app'?[]:serviceNames.get(row.pid)||[]
    const meta=[row.parent?'Parent '+row.parent:'',host.length?host.join(', '):''].filter(Boolean).join(' / ')
    if(meta)name.append(el('small','',meta))
    if(row.hung)name.append(el('small','warn','Not responding'))
    tr.append(name,el('td','',row.pid),el('td','live',row.cpu==null?'-':row.cpu+'%'),
      el('td','',row.mb==null?'-':row.mb+' MB'),el('td','',row.threads),el('td','',row.windows))
   }
   body.append(tr)
  }
  grid.replaceChildren(table)
 }
 field.oninput=sort.onchange=draw
 grid.redraw=draw;draw();refreshMonitor()
}
async function refreshMonitor(force=false){
 if(monitorBusy||view!=='apps'||state.guest||!['processes','services'].includes(appsView))return
 if(!force&&performance.now()<monitorNext)return
 monitorBusy=true
 try{
  monitorCache=await api('monitor',{refresh:force})
  $('processGrid')?.redraw?.()
 }catch(err){
  monitorCache=null
  const grid=$('processGrid')
  if(grid){grid.redraw();grid.replaceChildren(el('p','warn','Windows data unavailable. Try Refresh.'))}
 }finally{monitorBusy=false;monitorNext=performance.now()+1900}
}
function switchApps(section,report){
 appsView=section;expand(false);show('apps',report)
}
function mountApps(container,report){
 const tiles=el('div','tiles')
 for(const [name,key] of Object.entries({...shortcuts,GCC:'settings',Edge:'globe',Tor:'globe',Terminal:'terminal',Kali:'layers'}))tiles.append(btn(name,key,()=>command(name)))
 const nav=el('div','appsTabs')
 if(state.guest){
  appsView='windows'
  for(const name of ['Browser','Files','Terminal'])tiles.append(btn('Kali '+name,'layers',async()=>{try{answer((await api('linux',{value:name})).message)}catch(e){answer(e.message,false)}}))
 }else{
  for(const [section,label] of [['windows','Windows'],['workspaces','Workspaces'],['installed','Installed apps'],['processes','Processes'],['services','Services'],['diagnostics','Diagnostics']]){
   const tab=btn(label,'',()=>switchApps(section),section===appsView?'chosen':'')
   tab.setAttribute('aria-pressed',String(section===appsView))
   tab.id='apps-'+section;nav.append(tab)
  }
 }
 container.append(nav)
 if(appsView==='windows')container.append(tiles)
 if(appsView==='diagnostics'){mountDiagnostics(container,report);return}
 if(appsView==='workspaces'){mountWorkspaces(container);return}
 if(appsView==='installed'){mountCatalog(container);return}
 if(appsView!=='windows'){monitorPanel(container,appsView);return}
 const input=el('input'),list=el('div')
 input.id='filter';input.placeholder='Filter by window title, application or PID'
 list.id='full';container.append(input,list)
 input.oninput=()=>appRows(list,true);input.oninput()
}
async function fileDigest(file,expected){
 if(!file)throw Error('Choose a local file.')
 if(file.size>128*1024*1024)throw Error('Select a file up to 128 MiB.')
 expected=expected.trim().toLowerCase()
 if(expected&&!/^[a-f0-9]{64}$/.test(expected))throw Error('Expected SHA-256 must contain 64 hexadecimal characters.')
 const bytes=await crypto.subtle.digest('SHA-256',await file.arrayBuffer())
 const result=Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('')
 return {result,match:expected?result===expected:null}
}
function integrityPanel(container){
 const file=el('input'),hash=el('input'),status=el('p','processStatus')
 file.type='file';file.setAttribute('aria-label','Local file')
 hash.placeholder='Expected SHA-256 (optional)';hash.setAttribute('aria-label','Expected SHA-256')
 const line=el('div','processTools')
 let seq=0
 file.onchange=hash.oninput=()=>{seq++;status.textContent=''}
 line.append(file,hash,btn('Check file','',async()=>{
  const id=++seq
  status.className='processStatus';status.textContent='Calculating locally...'
  try{
   const {result,match}=await fileDigest(file.files[0],hash.value)
   if(seq!==id)return
   status.className='processStatus '+(match===null?'':match?'live':'warn')
   status.textContent=(match===null?'SHA-256 / ':match?'Matches / ':'Mismatch / ')+result
  }catch(e){if(seq===id)status.textContent=e.message}
 }))
 container.append(el('h3','','File integrity'),el('p','processStatus','Compare a file with a trusted SHA-256 value. Files up to 128 MiB stay in this browser.'),line,status)
}
async function mountDiagnostics(container,report){
 const tools=el('div','processTools'),status=el('p','processStatus','Reading available reports...'),output=el('div','diagOutput'),integrity=el('div','integrity')
 container.append(tools,status,output,integrity);integrityPanel(integrity)
 if(report){
  const filter=el('input'),grid=el('div','reportRows'),head=el('div','processTools')
  filter.placeholder='Filter report';filter.setAttribute('aria-label',filter.placeholder)
  grid.id='reportRows'
  const heading=el('h3','',report.title)
  head.append(heading,filter,btn('Clear report','',()=>switchApps('diagnostics')))
  output.append(head,el('p','processStatus',(report.admin?'Administrator':'Standard access')+' / '+new Date().toLocaleTimeString()+' / '+report.rows.length+' entries'+(report.limited?' / Results truncated':'')))
  for(const error of report.errors)output.append(el('p','warn',error))
  if(report.key==='defender')output.append(el('p','processStatus','Scan completion times and recorded detections only. This check does not run a scan.'))
  if(report.key==='events')output.append(el('p','processStatus','Latest 60 critical and error events from the System log in the last 24 hours.'))
  filter.oninput=()=>{
   grid.replaceChildren()
   for(const [label,value] of report.rows){
    if(!(label+' '+value).toLowerCase().includes(filter.value.toLowerCase()))continue
    const row=el('div','diagLine')
    row.append(el('strong','',label),el('span','',value));grid.append(row)
   }
   if(!grid.children.length)grid.append(el('p','processStatus',report.errors.length&&!report.rows.length?'Data unavailable.':'No matching entries.'))
  }
  filter.oninput();output.append(grid)
 }
 try{
  const {titles,installed}=await api('diagnostics')
  const select=el('select'),privileged=btn('Request admin report','',()=>run('diagnostic',{key:select.value,admin:true}),'orange')
  select.id='reportType';select.setAttribute('aria-label','Report')
  privileged.id='adminReport'
  for(const [key,title] of Object.entries(titles))select.add(new Option(title,key))
  select.value=report?.key||'health'
  select.onchange=()=>{privileged.disabled=!installed||select.value==='health'}
  select.onchange()
  const standard=btn('Read locally','',()=>run('diagnostic',{key:select.value,admin:false}),'green')
  standard.id='readReport'
  tools.append(select,standard,privileged)
  status.textContent=installed?'Read only. Each protected report needs your review and Windows elevation.':'Standard access. The optional administrator service is not installed. See README.md for setup.'
 }catch(e){status.textContent=e.message}
}
async function mountWorkspaces(container){
 const status=el('p','processStatus','Reading window positions...'),body=el('div','layoutBody')
 container.append(status,body)
 try{
  const {windows,screens,groups}=await api('workspaces')
  status.textContent='Select up to eight windows. Groups save titles and positions locally. Reopen missing windows before restoring.'
  const selected=new Set(),display=el('select'),name=el('input')
  display.id='layoutDisplay';display.setAttribute('aria-label','Target monitor')
  screens.forEach(([l,t,r,b],i)=>display.add(new Option('Monitor '+(i+1)+' / '+(r-l)+' x '+(b-t),i+1)))
  display.value='1'
  name.placeholder='Project name';name.id='layoutName';name.maxLength=48;name.setAttribute('aria-label','Project name')
  const controls=el('div','processTools'),list=el('div','layoutList'),saved=el('div','layoutSaved')
  const change=(mode,label=name.value)=>run('layout',{mode,name:label,screen:Number(display.value),ids:[...selected]})
  const move=btn('Move to monitor','',()=>change('move')),tile=btn('Arrange','',()=>change('tile'),'green')
  const save=btn('Save group','',()=>change('save')),count=el('small')
  move.id='layoutMove';tile.id='layoutTile';save.id='layoutSave'
  function update(){
   count.textContent=selected.size+' / 8 selected'
   move.disabled=selected.size!==1
   tile.disabled=!selected.size
   save.disabled=!selected.size||!name.value.trim()
  }
  name.oninput=update;update()
  controls.append(count,display,move,tile,btn('Refresh','',()=>switchApps('workspaces')))
  for(const a of windows){
   const line=el('label','layoutItem'),check=el('input')
   check.type='checkbox';check.id='pick-'+a.id
   check.onchange=()=>{
    if(check.checked&&selected.size>=8){check.checked=false;return}
    if(check.checked)selected.add(a.id);else selected.delete(a.id)
    update()
   }
   line.append(check,el('span','',a.title),el('small','',a.name+' / '+a.pid+' / M'+a.screen+' / '+a.state))
   list.append(line)
  }
  if(!windows.length)list.append(el('p','processStatus','No eligible windows. Open an app and refresh.'))
  const groupLine=el('div','processTools')
  groupLine.append(name,save)
  saved.append(el('h3','','Project groups'),groupLine)
  if(!groups.length)saved.append(el('p','processStatus','Select the windows for a project and give the group a name.'))
  for(const g of groups){
   const line=el('div','row')
   line.append(el('strong','',g.name+' ('+g.count+')'),btn('Restore','',()=>change('restore',g.name)),btn('Forget','',()=>change('forget',g.name),'link'))
   saved.append(line)
  }
  const main=el('div')
  main.append(controls,list);body.append(main,saved)
 }catch(e){status.textContent=e.message}
}
function mountCatalog(container){
 const input=el('input'),rows=el('div'),status=el('small'),tools=el('div','tools')
 let apps=[],limit=10
 input.placeholder='Find a Windows app or alias'
 input.setAttribute('aria-label','Find a Windows app or alias')
 function render(){
  const term=input.value.toLowerCase().trim()
  const visible=apps.filter(a=>(a.name+' '+a.alias).toLowerCase().includes(term))
  status.textContent=visible.length+' apps'
  rows.replaceChildren()
  for(const a of visible.slice(0,limit)){
   const row=el('div','row')
   const from=el('select')
   for(const l of a.launchers||[])from.add(new Option(l.source,l.id))
   from.value=a.id;from.hidden=(a.launchers||[]).length<2;from.title='How Windows starts '+a.name;from.setAttribute('aria-label',from.title)
   from.onchange=async()=>{try{apps=(await api('prefer',{id:from.value})).apps;render()}catch(e){note(e.message)}}
   row.append(el('strong','',a.name),from,el('span','mem',a.alias),
    btn('Alias','',async()=>{
     const alias=window.prompt('Launch alias for '+a.name+'. Leave blank to remove it.',a.alias)
     if(alias===null)return
     try{apps=(await api('alias',{id:a.id,alias})).apps;render()}catch(e){note(e.message)}
    },'link'),btn('Open','',()=>run('indexed',a.id)))
   rows.append(row)
  }
  if(visible.length>limit)rows.append(btn('Show more','',()=>{limit+=20;render()}))
 }
 async function load(refresh){
  status.textContent='Reading Windows apps...'
  try{
   const result=await api('catalog',{refresh})
   apps=result.apps||[];render()
   if(result.errors?.length)note('Unavailable sources: '+result.errors.join(', '))
  }catch(e){status.textContent=e.message}
 }
 input.oninput=()=>{limit=10;render()}
 tools.append(input,btn('Refresh','',()=>load(true)),status)
 container.append(el('h2','','Installed apps'),tools,rows);load(false)
}
function show(id,report){
 if(id==='tasks')expand(false)
 view=id;$('home').hidden=id!=='home';$('workspace').hidden=id==='home'
 $('pageTitle').textContent=id==='home'?'Command center':pages[id][0]
 Array.from($('nav').children).forEach((b,i)=>b.classList.toggle('active',Object.keys(pages)[i]===id))
 renderPage(report)
 if(id==='home')requestAnimationFrame(()=>{for(let [id,,,,color] of metrics)graph(id,color);window.draw?.(performance.now())})
}
function renderPage(report){
 let w=$('workspace');w.replaceChildren()
 if(view==='apps'){mountApps(w,report)
 }else if(view==='tasks'){mountTasks(w)
 }else if(view==='activity'){
 w.append(el('h2','','Session activity'),el('p','','In memory only. Close this window to clear the session.'))
 for(let [t,msg] of events){let r=el('div','row');r.append(el('small','',t),el('span','',msg));w.append(r)}
 }else if(view==='control'){
 let cols=el('div','twocol'),a=el('div'),b=el('div');cols.append(a,b);w.append(cols)
 function line(p,name,...controls){let x=el('div','setting');x.append(el('span','',name),...controls);p.append(x)}
 function toggle(name,key,base=false){
 let t=btn('',null,()=>{pref(key,!(prefs[key]??base));refresh()})
 function refresh(){let v=prefs[key]??base;t.textContent=v?'On':'Off';t.classList.toggle('on',v);t.classList.add('switch');t.setAttribute('role','switch');t.setAttribute('aria-label',name);t.setAttribute('aria-checked',String(v))}
 refresh();line(b,name,t)
 }
 a.append(el('h2','','Windows controls'))
 let vol=el('input');vol.type='range';vol.value=state.volume??0;vol.disabled=state.volume==null;let output=el('span','mem',state.volume==null?'Unavailable':vol.value+'%')
 vol.setAttribute('aria-label','Output volume')
 function level(){vol.style.setProperty('--level',vol.value+'%')}
 level();vol.oninput=()=>{level();output.textContent=vol.value+'%'};vol.onchange=()=>run('volume',+vol.value)
 line(a,'Output volume',output,vol)
 line(a,'Session',btn('Lock Windows','lock',()=>command('Lock')))
 line(a,'Wi-Fi',btn('Disconnect','',()=>run('disconnect','')),btn('Reconnect','',()=>run('reconnect','')))
 let drive=el('select');for(let n of ['','D','E','F','G','H','I','J','K','L','M','N','O','P','Q','R','S','T','U','V','W','X','Y','Z'])drive.add(new Option(n?n+':':'Drive',n))
 drive.value=prefs.drive||'';drive.onchange=()=>pref('drive',drive.value)
 line(a,'VeraCrypt',drive,btn('Dismount','',()=>run('vault',drive.value)))
 line(a,'Workspace',btn('Hide panel','',()=>blackout()))
 if(state.paired&&!state.guest)line(a,'Kali link',el('small','','ENABLED'),btn('Revoke','',async()=>{try{await api('revoke');state.paired=false;renderPage();note('Pairing revoked')}catch(e){note(e.message)}}))
 else line(a,'Kali link',el('small','',state.guest?'GUEST':'LOCAL ONLY'))
 line(a,'ESP32',btn('Connect USB','link',()=>connectController()))
 if(!state.guest){
 a.append(el('h2','','My routine'))
 const group=el('div','tiles')
 for(const n of ['Chrome','Files','Notepad','Downloads']){
    let chip=btn(n,'',()=>{
       const names=prefs.routine||[]
       if(!names.includes(n)&&names.length>=3)return note('Choose up to three apps.')
       pref('routine',names.includes(n)?names.filter(x=>x!==n):[...names,n]);renderPage()
    })
    chip.classList.toggle('chosen',!!prefs.routine?.includes(n));group.append(chip)
 }
 a.append(group)
 line(a,'Up to three apps',btn('Run routine','play',runRoutine))
 }
 b.append(el('h2','','NYX preferences'))
 line(b,'Speech input',el('small','',state.speech||'Windows only'))
 toggle('Speak replies','speak',true);toggle('Mute memory alerts','mute')
 if(!state.guest){
   toggle('Station mode','station')
   b.append(el('p','processStatus','Desktop mode follows window changes. Turn on Station mode to keep NEXUS in place. Ctrl+Alt+N toggles between NEXUS and your last app.'))
   line(b,'Microphone',micPicker())
   line(b,'Offline chat',el('small','',state.cached?.includes('qwen3.5:4b')?'Qwen 3.5 4B on disk':'Qwen missing · commands available'))
   const fishStatus=el('small','',lastVoiceStatus)
   fishStatus.id='fishStatus';fishStatus.setAttribute('role','status')
   line(b,'Fish Audio',fishStatus,btn('Test Fish Free','play',previewVoice))
   line(b,'Personal notes',btn('Manage memory','edit',showMemory))
   const budget=el('small','','Checking local usage…')
   line(b,'DeepSeek',budget)
   api('usage').then(u=>{budget.textContent=money(u.spent)+' / $'+(u.cap/1e6).toFixed(2)+' · $1 reserve'
     budget.title='Today '+money(u.today)+' · Month '+money(u.month)+' · Reserved '+money(u.held)
   }).catch(()=>budget.textContent='Usage unavailable')
 }
 let threshold=el('input');threshold.type='number';threshold.min=50;threshold.max=100;threshold.value=prefs.limit||90;threshold.onchange=()=>pref('limit',Math.max(50,Math.min(100,+threshold.value)))
 line(b,'RAM alert %',threshold)
 line(b,'Snapshot test',btn('Vision test','',()=>visionTest()))
 line(b,'Preferences',btn('Reset','',()=>{prefs={};setRoute('flash');save();renderPage()}))
 b.append(el('p','','Hold P or MIC for English. Click Wake off to arm local wake-word detection. Say NYX and wait for the beep. Local commands work offline. The selected model stays active. NYX keeps up to 20 cloud exchanges or 8 local exchanges in this tab. Check the preview before sharing context across providers. Fish Free receives spoken English replies, including command confirmations. Local mode stays silent. Talk only pauses chat commands. Review voice lets you edit speech before sending. Pro and Super VL require a preview.'))
 }
}
function visionTest(){
 let canvas=el('canvas');canvas.width=540;canvas.height=260;let c=canvas.getContext('2d')
 c.fillStyle='#101918';c.fillRect(0,0,540,260);c.fillStyle='#f6faf8';c.font='bold 24px Segoe UI';c.fillText('Demo workstation',28,42)
 ;['Memory     94%','CPU           36%','Disk           57%'].forEach((label,i)=>{
 let y=i*60+81;c.font='18px Consolas';c.fillText(label,28,y+9);c.fillStyle=i?'#bafa80':'#ff9955';c.fillRect(230,y-5,[259,100,159][i],14);c.fillStyle='#f6faf8'})
 if(prefs.offline||route==='local')return run('screen_text',canvas.toDataURL())
 run('cloud',{text:'Which resource in this synthetic dashboard is over 90%? Reply in one short sentence.',image:canvas.toDataURL()})
}
let busySince=null,lastAlert=-Infinity
function refresh(){
 let s=state
 // Locked in the meantime: this page belongs to the desktop then.
 if(s.who){location.replace('/desk');return}
 $('engine').textContent=s.guest?'Windows panel required':s.speech==='whisper.cpp'?'Whisper · local':'Windows speech · fallback'
 $('switchApp').hidden=!!s.guest
 $('undo').hidden=!s.undo||!!s.guest
 $('undo').title='Undo '+(s.undo||'')
 $('testMic').disabled=$('mic').disabled=$('wake').disabled=!!s.guest||!!window.isMuted?.()
 if(s.emergency!=null){
  const stopped=lastEmergency!=null&&lastEmergency!==s.emergency
  lastEmergency=s.emergency
  if(stopped){interrupt();return}
 }
 $('health').textContent='Online';$('health').style.color=''
 $('hostname').textContent=(s.host||'Windows').toUpperCase()
 $('where').textContent=s.guest?'KALI → WINDOWS':s.paired?'PAIRED HOST':'WINDOWS  /  LOCAL'
 $('network').parentElement.title=s.connected==null?'Link unknown':s.connected?'Active network interface':'No active network interface'
 $('counter').textContent='CLOUD CALLS  '+s.cloud
 $('uptime').textContent=s.up==null?'UPTIME —':'UPTIME  '+Math.floor(s.up/3600)+'H '+Math.floor(s.up/60%60)+'M'
 if(lastSample!==s.sample){
 lastSample=s.sample
 for(const [id,,,,color] of metrics){
 let v=s[id];$(id).textContent=v==null?'—':v>9999?Math.round(v/1000)+'k':v
 if(v!=null){traces[id].push(v);if(traces[id].length>36)traces[id].shift()}else traces[id]=[]
 if(view==='home')graph(id,color)
 }
 appRows($('rows'));if(view==='apps'&&appsView==='windows'&&$('full')&&!$('full').contains(document.activeElement))appRows($('full'),true)
 if(s.ram>(prefs.limit||90)){
 busySince??=s.sample
 if(!prefs.mute&&s.sample-busySince>=60&&s.sample-lastAlert>=600){
 lastAlert=s.sample;$('alert').hidden=false;$('alert').replaceChildren('Memory high for one minute. ',btn('Show top apps','',()=>{run('memory','');$('alert').hidden=true}),btn('Dismiss','',()=>$('alert').hidden=true))
 }}else busySince=null
 }
 for(const t of s.rang||[]){
  const done=t.alarm?(t.missed?'You missed this: '+(t.label||'an alarm')+', '+t.alarm+'.':'It is '+t.alarm.replace(' today','')+'. '+(t.label?'Reminder: '+t.label+'.':'')):t.label?t.label[0].toUpperCase()+t.label.slice(1)+' is done.':'Your timer is done.'
  bubble('NYX',done);note(done)
  if(!approval)$('reply').textContent=done
  chirp?.();setTimeout(()=>chirp?.(),450);setTimeout(()=>chirp?.(),900)
 }
 $('timers').textContent=(s.timers||[]).map(t=>(t.label||'Timer')+' '+(t.left>=3600?Math.floor(t.left/3600)+':':'')+String(Math.floor(t.left%3600/60)).padStart(2,'0')+':'+String(t.left%60).padStart(2,'0')).join('  ·  ')
 if(!s.guest){updatePlan(s.plan);refreshMonitor()}
 if(s.pending&&!s.guest&&$('blank').hidden&&s.pending.id!==declined)review(s.pending)
 else if(approval&&!s.pending){if(s.expired===approval.id)requestExpired();else{hideDialog();phase('READY');$('reply').textContent='Request closed.'}}
 let job=activeJob,a=s.answer
 if(job&&s.version>job.version&&(!a||a.id!==job.id)){activeJob=null;phase('STOPPED');$('reply').textContent='Task replaced or stopped.'}
 if(job&&a&&a.id===job.id&&flow.valid(job.flow)){
 if(a.text){
  $('reply').textContent=summary(a.text);$('reply').scrollTop=$('reply').scrollHeight
  if(!window.isSpeaking?.())phase('REPLYING')
  if(!job.quiet&&!job.screen&&!a.done&&job.selected==='flash')queueReply(a.text,false,job.t)
 }
 if(a.done){
 activeJob=null
 if(a.error){window.stopAudio?.();answer(a.error,!job.quiet&&!job.snapshot,job.t,FAILED);offerSnapshotRetry(job.snapshot,a.retryAfter)}
 else if(a.actionReady){resolveAction(job)}
 else{
  $('reply').textContent=summary(a.text);bubble('NYX',a.text)
  if(!window.isSpeaking?.())phase('READY')
  if(job.screen)$('speakTime').textContent='Snapshot / text only'
  if(!job.quiet&&!job.screen)queueReply(a.text,true,job.t)
  else window.followAfterReply?.()
  rememberTurn(job,a.text)
 }
 if(a.suggestion&&!a.error){
    const s=a.suggestion,button=btn('Review suggestion','edit',()=>{button.remove();run(s.kind,s.value)})
    $('thread').append(button);$('thread').scrollTop=$('thread').scrollHeight
 }
 const latency=a.firstMs==null?a.ms+' ms':'first text '+a.firstMs+' ms · total '+a.ms+' ms'
 const charge=a.cost?' · '+money(a.cost)+(a.held?' held':' est.'):''
 note((a.model||'NYX')+' · '+(a.error||latency)+charge)
 $('thinkTime').textContent=latency+charge
 }}
}
async function poll(){
 if(polling)return
 polling=true;let id=flow.seq
 try{let s=await api('status',{tab:tabId});if(flow.valid(id)){const changed=state.speech!==s.speech||String(state.cached)!==String(s.cached);state=s;refresh();if(changed&&view==='control')renderPage()}}
 catch(e){$('health').textContent='Offline';$('health').style.color='var(--orange)'}
 finally{polling=false;pollTimer=setTimeout(poll,activeJob?110:350)}
}
function tick(){$('clock').textContent=new Date().toTimeString().slice(0,8)}
tick();setInterval(tick,1000);show('home')
api('settings').then(p=>{prefs={...p,...prefs};setRoute(prefs.route||(prefs.offline?'local':'flash'));if(view==='control')renderPage()}).catch(()=>note('Preferences unavailable.'))
setRoute('flash');poll();note('Local controls ready')
