const test=require('node:test'),assert=require('node:assert/strict')
const {Flow}=require('../web/state.js')
test('cancel and pause ignore old jobs',()=>{let f=new Flow(),a=f.next(); f.cancel(); assert.equal(f.valid(a),false); let b=f.next();f.pause();assert(!f.valid(b));assert(f.valid(f.next()))})
const {serialEvent}=require('../web/state.js')
test('disconnect and blackout cancel',()=>{
 for(let x of ['NX1 DENY','NX1 BLACKOUT','lost'])assert.equal(serialEvent(x),'cancel')
 assert.equal(serialEvent('NX1 EXEC'),null)
})
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path')
function panel(){
 const read=name=>fs.readFileSync(path.join(__dirname,'../web',name),'utf8')
 const html=read('index.html'),nodes={},calls=[]
 const gradient={addColorStop(){}}
 const ctx=new Proxy({},{get:()=>()=>gradient})
 class Element{
  constructor(){this.parentElement={};this.style={setProperty(){}};this.classList={toggle(){},add(){},remove(){}};this.children=[];this.hidden=false;this.value='';this.clientWidth=168;this.clientHeight=100}
  set id(v){nodes[v]=this}
  set innerHTML(v){for(const m of v.matchAll(/id="([^"]+)"/g))new Element().id=m[1]}
  setAttribute(){} removeAttribute(){} getContext(){return ctx}
  add(v){this.children.push(v)} append(...v){this.children.push(...v)}
  replaceChildren(...v){this.children=v} contains(){return false}
  focus(){} showModal(){this.open=true} close(){this.open=false}
  click(){this.onclick()}
 }
 for(const m of html.matchAll(/id="([^"]+)"[^>]*>/g)){const e=new Element();e.id=m[1];e.hidden=m[0].includes('hidden')}
 const document={querySelector:()=>({content:'test'}),createElement:()=>new Element(),querySelectorAll:()=>[],getElementById:id=>nodes[id],addEventListener(){}}
 const sandbox={crypto:require('node:crypto').webcrypto,document,devicePixelRatio:1,matchMedia:()=>({matches:false}),performance,AbortSignal,AbortController,Option:Element,btoa,
  clearTimeout(){},clearInterval(){},
  addEventListener(){},requestAnimationFrame(){},setTimeout(){},setInterval(){},
  fetch:async(url,request)=>{
   let b=JSON.parse(request.body);calls.push([url,b])
   return {ok:true,json:async()=>url==='/command'?{pending:{id:'ask',kind:'cloud',preview:b.value,title:'Preview'}}:url==='/status'?{sample:10,apps:[],cloud:0}:{}}
  }}
 sandbox.window=sandbox
 const run=code=>vm.runInContext(code,sandbox)
 vm.createContext(sandbox)
 for(const m of html.matchAll(/script src="\/([^"]+)"/g))run(read(m[1]))
 return {nodes,run,calls}
}
const settle=()=>new Promise(resolve=>setImmediate(resolve))
test('approved model stays selected and carries the code across a follow-up',async()=>{
 const {run,nodes}=panel();await settle()
 for(const provider of ['pro','nvidia']){
  nodes.route.value=provider;nodes.route.onchange()
  run("var sent=[];api=async(op,b)=>{sent.push([op,b]);if(op==='command')return {pending:{id:'r',kind:'cloud',preview:{text:b.value,provider:route,history:b.history}}};if(op==='confirm')return {job:'j',version:1};return {}};prefs.speak=false;submit('Write Python')")
  await settle();nodes.approve.click();await settle()
  run("state={version:1,answer:{id:'j',text:'def greet():\\n    print(42)',done:true,ms:111}};refresh();submit('make it more complex')")
  await settle()
  assert.equal(run('route'),provider)
  assert.equal(run("sent.filter(([op])=>op==='command').at(-1)[1].history.at(-2)"),'Write Python')
  assert.match(nodes.preview.textContent,/def greet\(\):\n    print\(42\)/)
  nodes.deny.click();await settle()
 }
 nodes.fresh.click()
 assert.equal(run('turns.length'),0)
})
test('local transcripts stay isolated and the cloud thread returns when switching back',async()=>{
 const {run}=panel();await settle()
 run("rememberTurn({question:'A',selected:'flash'},'Python');setRoute('local');rememberTurn({question:'private',selected:'local'},'private result');setRoute('pro')")
 assert.equal(run("turns.join('/')"),'A/Python')
 assert.equal(run('localTurns.length'),2)
})
test('mic test and low confidence never auto-send a command',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("checkSample('abc',{text:'Open GCC',ms:100},[new Float32Array(40)]);sendTranscript('Open GCC',true)")
 assert.equal(nodes.prompt.value,'Open GCC')
 assert.equal(nodes.phase.textContent,'REVIEW')
 assert(!calls.some(([url])=>url==='/command'||url==='/speech'))
 nodes.clearMic.click()
 assert(run('sampleClip===null'))
})
test('one snapshot stops capture and requires review before any provider gets it',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("var ended=0,navigator={mediaDevices:{getDisplayMedia:async()=>({getTracks:()=>[{stop(){ended++}}]})}};var oldEl=el;el=(tag,...args)=>tag==='video'?{play:async()=>{},videoWidth:100,videoHeight:100}:tag==='canvas'?{getContext:()=>({drawImage(){}}),toDataURL:()=> 'data:image/png;base64,abc'}:oldEl(tag,...args)")
 await run("captureOnce()");await settle()
 assert.equal(run('ended'),1)
 assert.equal(nodes.approval.open,true)
 assert.equal(calls.find(([op])=>op==='/command')[1].value.provider,'nvidia')
 assert(!calls.some(([op])=>op==='/confirm'))
})
async function snapshotPanel(provider='flash'){
 const p=panel();await settle()
 p.run(`
  var sent=[],spoken=[],frame={text:'Explain this',image:'fake-pixels',provider:'${provider}'}
  queueReply=(...args)=>spoken.push(args)
  api=async(op,b)=>{
   sent.push([op,b])
   if(op==='confirm')return {job:'image',version:1}
   if(op==='command')return {job:'chat',version:2}
   return {}
  }
  function finishJob(text,extra={}){
   state={version:1,answer:{id:'image',text,done:true,ms:80,...extra}}
   refresh()
  }
  rememberTurn({question:'Previous topic',selected:'nvidia'},'Forum outage')
  review({id:'share',kind:'cloud',preview:frame})
 `)
 p.nodes.approve.click();await settle()
 return p
}
test('screen explanation survives the GitHub follow-ups without replaying the frame or the old topic',async()=>{
 const {run,nodes}=await snapshotPanel()
 run("finishJob('Reading',{done:false});finishJob('GitHub reports Fish Audio OAuth email access.')")
 assert.equal(run('spoken.length'),0)
 for(const text of ['github sent me this and i do not understant what do they want','the email is in the napshot i gave u','yeah so is it smth important or like security thing ?']){
  run('submit('+JSON.stringify(text)+')');await settle()
  const request=run("sent.filter(([op])=>op==='command').at(-1)[1]")
  assert.equal(request.previousProvider,'flash')
  assert.equal(request.value,text)
  assert.equal(request.history[0],'Explain this')
  assert.equal(request.history[1],'[Earlier snapshot] GitHub reports Fish Audio OAuth email access.')
  assert.doesNotMatch(JSON.stringify(request),/fake-pixels|Forum outage|Reading/)
  run("finishJob('An authorization notice.',{id:'chat'})")
 }
 run("setRoute('local');submit('what was that?')");await settle()
 assert.equal(run("sent.filter(([op])=>op==='command').at(-1)[1].history.length"),0)
 nodes.fresh.click();await settle()
 assert.equal(run('turns.length'),0)
 assert.equal(run('lastProvider'),null)
})
test('a new frame replaces the prior topic and carries the true provider into the transfer check',async()=>{
 const {run,nodes}=await snapshotPanel()
 run("finishJob('A forum thread');review({id:'next',kind:'cloud',preview:{...frame,provider:'nvidia'}})")
 nodes.approve.click();await settle()
 run("finishJob('A warning email');submit('is it serious?')");await settle()
 const request=run("sent.filter(([op])=>op==='command').at(-1)[1]")
 assert.equal(request.route,'flash')
 assert.equal(request.previousProvider,'nvidia')
 assert.deepEqual([...request.history],['Explain this','[Earlier snapshot] A warning email'])
})
test('failed and stopped image jobs leave no stale description or partial reply',async()=>{
 for(const result of ["finishJob('Partial',{error:'HTTP 503',retryAfter:30})","interrupt();finishJob('Late')"]){
  const {run}=await snapshotPanel('nvidia')
  run(result);await settle()
  run("submit('what does it mean?')");await settle()
  assert.equal(run("sent.filter(([op])=>op==='command').at(-1)[1].history.length"),0)
  assert.equal(run('retrySnapshot'),null)
 }
})
test('P holds the mic once and releases even after focus moves, typing stays untouched',async()=>{
 const {run}=panel();await settle()
 run(`var starts=0,ends=0,key={code:'KeyP',preventDefault(){}}
 listen=fromP=>{starts++;pHeld=fromP;held=true}
 finish=()=>{ends++;pHeld=false;held=false}
 pressToTalk({...key,target:{closest:()=>true}})
 pressToTalk({...key,target:{isContentEditable:true}})
 pressToTalk({...key,ctrlKey:true})
 pressToTalk({...key,code:'KeyX'})
 voiceMuted=true;pressToTalk(key);voiceMuted=false
 pressToTalk({...key,repeat:true})`)
 assert.equal(run('starts'),0)
 run('pressToTalk(key);pressToTalk(key);releaseToTalk({...key,code:"KeyX"})')
 assert.equal(run('starts'),1)
 assert.equal(run('ends'),0)
 run('releaseToTalk(key);releaseToTalk(key)')
 assert.equal(run('ends'),1)
})
test('a completed Flash tool is resolved once, with the controller result shown',async()=>{
 const {run,nodes}=panel();await settle()
 run("prefs.speak=false;var requests=[];api=async(op,b)=>{requests.push([op,b]);return {message:'Chrome is open.'}};activeJob={flow:flow.seq,id:'abc',selected:'flash',question:'Bring up my browser',version:2};state={version:2,answer:{id:'abc',done:true,actionReady:true,ms:800}};refresh();refresh()")
 await settle()
 assert.equal(run('requests.length'),1)
 assert.equal(run('requests[0][0]'),'resolve')
 assert.equal(nodes.reply.textContent,'Chrome is open.')
 assert.equal(run('turns[1]'),'Chrome is open.')
})
test('live captions are display only and never submitted as commands',async()=>{
 const {nodes,run,calls}=panel();await settle()
 run(`var preview;api=(op,b)=>{preview=b;return Promise.resolve({text:'open chrome'})}
      var clip=recording={frames:[new Float32Array(16000)],ctx:{sampleRate:16000},language:'ar',version:3}
      caption(clip)`)
 await settle()
 assert.equal(run('preview.partial'),true)
 assert.equal(run('preview.language'),'ar')
 assert.equal(nodes.reply.textContent,'open chrome')
 assert(!calls.some(([u])=>u==='/command'))
 assert.equal(nodes.thread.children.length,0)
})
test('a late live caption cannot overwrite Stop',async()=>{
 const {nodes,run}=panel();await settle()
 run(`var done;api=()=>new Promise(ok=>done=ok)
  caption(recording={frames:[new Float32Array(16000)],ctx:{sampleRate:16000},language:'en',version:1})
  recording=null; $('reply').textContent='Stopped.';done({text:'late'})`)
 await settle();assert.equal(nodes.reply.textContent,'Stopped.')
})
test('English voice only and unavailable microphone leaves text usable',async()=>{
 const {nodes,run,calls}=panel();await settle()
 assert.equal(nodes.language,undefined)
 await run('listen()');await settle()
 assert.equal(run('held'),false)
 assert.match(nodes.reply.textContent,/Microphone unavailable/)
 run("submit('Memory usage')");await settle()
 assert.equal(calls.at(-1)[1].value,'Memory usage')
})
test('streaming text is visible and stopped jobs stay cancelled',async()=>{
 const {nodes,run}=panel();await settle()
 run(`activeJob={flow:flow.seq,id:'a',version:1};state={version:1,answer:{id:'a',text:'Partial'}};refresh()`)
 assert.equal(nodes.reply.textContent,'Partial')
 run("interrupt();state.answer={id:'a',text:'Late',done:true};refresh()")
 assert.equal(nodes.reply.textContent,'Stopped.')
})
test('panel loads all scripts and previews one DeepSeek Pro message',async()=>{
 const {nodes,run,calls}=panel();await settle()
 assert.equal(nodes.health.textContent,'Online')
 run("show('apps');show('control');show('home');draw(12);wave(12)")
 nodes.route.value='pro';nodes.route.onchange()
 run("submit('Write Python')");await settle()
 assert.equal(calls.find(([url])=>url==='/command')[1].route,'pro')
 assert.equal(nodes.approval.open,true)
 assert.equal(nodes.preview.textContent,'Write Python')
 assert.equal(run('route'),'pro')
 run("handleSerial('NX1 LOCAL');handleSerial('lost')")
 assert.equal(nodes.approval.open,false)
 assert.equal(calls.at(-1)[0],'/cancel')
})
test('alert uses a continuous minute and respects mute and cooldown',async()=>{
 const {nodes,run}=panel();await settle()
 const tick=(sample,ram)=>run('state={sample:'+sample+',ram:'+ram+'};refresh()')
 tick(100,91);tick(155,null);tick(160,94);tick(218,94)
 assert(nodes.alert.hidden)
 tick(220,94);assert(!nodes.alert.hidden)
 nodes.alert.hidden=true;tick(300,94);assert(nodes.alert.hidden)
 run('prefs.mute=true');tick(821,94);assert(nodes.alert.hidden)
})
test('releasing MIC stops capture even when the companion is slow',async()=>{
 const {run}=panel();await settle()
 run(`var closed=0,ready, navigator={mediaDevices:{getUserMedia:async()=>({getTracks:()=>[{stop(){closed++}}]})}}
 var AudioContext=class{createMediaStreamSource(){return {connect(){},disconnect(){}}}
 createScriptProcessor(){return {connect(){},disconnect(){}}}close(){} resume(){}}
 api=()=>new Promise(ok=>ready=ok);listen()`)
 await settle()
 run('finish()')
 assert.equal(run('closed'),1)
 run('interrupt()')
})
test('Stop cancels Fish and ignores late audio', async()=>{
 const {run,nodes}=panel();await settle()
 run("var stopped=false,signal,finish;outputContext={state:'running'};fetch=async(url,o)=>url==='/speech'?new Promise(ok=>{signal=o.signal;finish=ok}):{ok:true,json:async()=>({})};speak('Hello.');interrupt();finish({ok:false})")
 await settle()
 assert(run('signal.aborted&&!playback'))
 assert.equal(nodes.phase.textContent,'STOPPED')
})
test('late microphone permission after stop releases audio and sends nothing',async()=>{
 const {nodes,run,calls}=panel();await settle()
 run("var stopped=0,grant;var navigator={mediaDevices:{getUserMedia:()=>new Promise(ok=>grant=ok)}};listen();interrupt();grant({getTracks:()=>[{stop(){stopped++}}]})")
 await settle()
 assert.equal(run('stopped'),1)
 assert(!calls.some(([url])=>url==='/voice'))
 assert.equal(nodes.phase.textContent,'STOPPED')
})

test('Arabic stays silent, code stays on screen and titles render as headings',async()=>{
 const {run,nodes}=panel();await settle()
 run(`var said=0,speechSynthesis={getVoices:()=>[{localService:true,name:'Win',lang:'ar'}],speak(){said++}}
 speak('مرحبا')
 answer('## Result',false)`)
 assert.equal(run('said'),0)
 assert.equal(nodes.reply.textContent,'Result')
 assert.equal(run("plainSpeech('**Ready**')"),'Ready')
 assert.equal(run("plainSpeech('@@@js\\nsecret()\\n@@@')".replaceAll('@@@','```')),'')
})
test('short wake word, idle timeout and session end',async()=>{
 const {run}=panel();await settle()
 assert(run("wakePhrase('Nyx!')"))
 assert(run("wakePhrase('Knicks.')"))
 assert(!run("wakePhrase('next window')"))
 assert(run(`endPhrase("That's all, NYX.")`))
 assert.equal(run('FOLLOW_UP'),20000)
})
test('streamed decimals stay together, with no added pause between Fish sentences',async()=>{
 const {run}=panel();await settle()
 run("var lines=[];fishSentence=(q,t)=>{lines.push(t);q.busy=false;drain(q)};queueReply('Memory is 12.',false)")
 assert.equal(run('lines.length'),0)
 run("queueReply('Memory is 12.6%. All clear.',true)")
 assert.equal(run('lines.join(\" \")'),'Memory is 12.6%. All clear.')
})
test('Fish speech streams signed PCM across odd chunk boundaries at natural speed',async()=>{
 const {run,nodes}=panel();await settle()
 run(`var samples=[],requestData,chunks=[[0],[128,0,64]],source
 outputContext={state:'running',currentTime:1,createBuffer(n,count,hz){
   const a=new Float32Array(count);samples.push(a);return {duration:count/hz,getChannelData:()=>a}
 },createBufferSource(){return source={connect(){},start(){},stop(){}}}}
 fetch=async(url,options)=>{requestData=JSON.parse(options.body)
 return {ok:true,body:{getReader:()=>({read:async()=>chunks.length?{value:new Uint8Array(chunks.shift())}:{done:true}})}}}
 queueReply('Hello, NitroCrack.',true,performance.now())`)
 await settle()
 assert.equal(run('Object.keys(requestData).join()'),'text')
 assert.equal(run('samples[0][0]'),-1)
 assert.equal(run('samples[0][1]'),.5)
 assert.equal(nodes.phase.textContent,'SPEAKING')
 run('source.onended()');await settle()
 assert.equal(nodes.phase.textContent,'READY')
})
test('local launch replies use Fish only, failure stays silent',async()=>{
 const {run,nodes}=panel();await settle()
 run("var said=0,requests=[],speechSynthesis={speak(){said++}};outputContext={state:'running'};fetch=async(url,o)=>{requests.push(JSON.parse(o.body));return {ok:false}};prefs.rate=.65;answer('Chrome is open.')")
 await settle()
 assert.equal(run("requests[0].text"),'Chrome is open.')
 assert.equal(run("requests[0].rate"),undefined)
 assert.equal(run("said"),0)
 assert.match(nodes.speakTime.textContent,/Text only/)
 assert(run('!playback'))
})
test('offline, private and muted replies never call Fish',async()=>{
 const {run,calls}=panel();await settle()
 run("outputContext={state:'running'};prefs.offline=true;speak('Private.');prefs.offline=false;voiceMuted=true;speak('Muted.');voiceMuted=false;api=async()=>({message:'Notes',private:true});submit('Show my memory')")
 await settle()
 assert(!calls.some(([url])=>url==='/speech'))
})
test('review can correct a transcript before conversation only sends it',async()=>{
 const {run,calls,nodes}=panel();await settle()
 nodes.reviewVoice.click();nodes.talkOnly.click()
 run("sendTranscript('Open Callie.')")
 assert.equal(nodes.prompt.value,'Open Callie.')
 assert(!calls.some(([url])=>url==='/command'))
 nodes.prompt.value='Open Kali.'
 nodes.compose.onsubmit({preventDefault(){}})
 await settle()
 const commands=calls.filter(([url])=>url==='/command')
 assert.equal(commands.length,1)
 assert.equal(commands[0][1].talkOnly,true)
 assert.equal(commands[0][1].value,'Open Kali.')
 assert(run("wakePhrase('Hi, Nex.')"))
})
test('wake to final command, filler, follow-up and mute',async()=>{
 const {run,nodes}=panel();await settle()
 run(`var transcript='NYX',commands=[],closed=false
 api=async op=>op==='voice'?{text:transcript,ms:1550}:{}
 submit=t=>commands.push(t)
 hands={generation:0,mode:'standby',stream:{getTracks:()=>[{stop(){closed=true}}]},src:{disconnect(){}},node:{disconnect(){}},ctx:{sampleRate:16000,close(){}}}
 var listenFor=t=>{transcript=t;return recognizeClip(hands,[new Float32Array(3000)])}`)
 await run("listenFor('next window')")
 assert.equal(run('hands.mode'),'standby')
 await run("listenFor('NYX.')")
 assert.equal(run('hands.mode'),'active')
 await run("listenFor('Umm.')")
 assert.equal(run('commands.length'),0)
 await run("listenFor('What time is it?')")
 assert.equal(run('commands[0]'),'What time is it?')
 assert.equal(run('hands.mode'),'waiting')
 run('followAfterReply()')
 assert.equal(run('hands.mode'),'active')
 await run("listenFor('Stand down.')")
 assert.equal(run('hands.mode'),'standby')
 nodes.quiet.click()
 assert(run('closed&&voiceMuted&&!hands'))
})

test('Tasks builds a reviewed plan, tracks its own run and keeps local results private',async()=>{
 const {nodes,run}=panel();await settle()
 run(`var sent=[];api=async(op,b)=>{
  sent.push([op,b])
  if(op==='features')return {actions:[{action:'sample_downloads',label:'Organize sample Downloads',hint:''}]}
  if(op==='command')return {pending:{id:'req',kind:'plan',title:'Move 1 file in SAMPLE Downloads?',preview:'app.py -> Programming/app.py'}}
  if(op==='confirm')return {plan:{id:'r',done:false,steps:[{state:'running',label:'app.py'}]}}
  return {}
 };show('tasks')`)
 await settle()
 assert.equal(nodes.planAction.value,'sample_downloads')
 nodes.addStep.click()
 assert.equal(nodes.addStep.disabled,true)
 nodes.reviewPlan.click()
 await settle()
 assert.match(nodes.preview.textContent,/Programming/)
 assert.equal(run("sent.some(([op])=>op==='confirm')"),false)
 nodes.approve.click();await settle()
 assert.equal(run('trackedPlan'),'r')
 assert.match(nodes.reply.textContent,/Step 1 of 1/)
 run("updatePlan({id:'other',done:true,steps:[]})")
 assert.equal(run('trackedPlan'),'r')
 run("updatePlan({id:'r',done:true,steps:[{state:'done',label:'app.py',detail:'download verified'}]})")
 assert.match(nodes.reply.textContent,/download verified/)
 assert.equal(run('trackedPlan'),null)
 assert.equal(run('turns.length'),0)
 assert.equal(nodes.planSteps.children[0].children[2].textContent,'download verified')
})

test('approval shows each destination, removes stale data and names the exact action',async()=>{
 const {run,nodes}=panel();await settle()
 run("review({id:'p',kind:'plan',title:'Move 2 files?',preview:'raw',details:{folder:'sample',scope:'Folder review',button:'Move 2 files',columns:['File','Destination'],rows:[{label:'Physics.md',value:'University'},{label:'abc.py',value:'Programming'}]}})")
 assert.equal(nodes.reviewRows.children.length,3)
 assert.equal(nodes.reviewRows.children[1].children[1].textContent,'University')
 assert.equal(nodes.approve.textContent,'Move 2 files')
 assert.equal(nodes.preview.hidden,true)
 run("review({id:'q',kind:'cloud',title:'Send?',preview:{text:'review me'}})")
 assert.equal(nodes.reviewRows.children.length,0)
 assert.equal(nodes.preview.hidden,false)
 assert.equal(nodes.preview.textContent,'review me')
 assert.equal(nodes.approve.textContent,'Send now')
})

test('an answer during a running task stays visible and the result is still announced',async()=>{
 const {run,nodes}=panel();await settle()
 run(`queueReply=()=>{};api=async(op,b)=>op==='confirm'?{plan:{id:'p',done:false,steps:[{state:'running',label:'One',detail:''},{state:'waiting',label:'Two',detail:''}]}}:
  op==='command'?{private:true,message:'It is noon.'}:{}
  approval={id:'x',kind:'plan'};run('plan','x',true)`)
 await settle()
 assert.match(nodes.reply.textContent,/Step 1 of 2/)
 run("submit('what time is it')");await settle()
 const step=(a,b,done=false)=>run("updatePlan({id:'p',done:"+done+",outcome:'All finished.',steps:[{state:'"+a+"',label:'One',detail:''},{state:'"+b+"',label:'Two',detail:''}]})")
 step('running','waiting')
 assert.equal(nodes.reply.textContent,'It is noon.')
 step('done','running')
 assert.match(nodes.reply.textContent,/Step 2 of 2/)
 step('done','done',true)
 assert.equal(nodes.reply.textContent,'All finished.')
 step('done','done',true)
 assert.equal(run('trackedPlan'),null)
})
test('Cancel closes only the open request and a late status cannot reopen it',async()=>{
 const {run,nodes}=panel();await settle()
 run(`var sent=[],resumed=0;followAfterReply=()=>resumed++;api=async(op,b)=>{sent.push([op,b]);return {}}
  startWatch('w');linkFrame({frameId:'f',image:'pixels',count:1});trackedPlan='p'
  review({id:'req',kind:'close',title:'Close it?'})`)
 nodes.deny.click();await settle()
 assert.equal(run("sent.map(x=>x[0]).join()"),'deny')
 assert.equal(run('sent[0][1].id'),'req')
 assert.equal(nodes.approval.open,false)
 assert.equal(nodes.reply.textContent,'Cancelled. Nothing was done.')
 assert.equal(nodes.phase.textContent,'READY')
 assert.equal(run('activeWatch'),'w')
 assert.equal(run('linkedFrame.id'),'f')
 assert.equal(run('trackedPlan'),'p')
 assert.equal(run('resumed'),1)
 run("state={sample:1,cloud:0,pending:{id:'req',kind:'close',title:'Close it?'}};refresh()")
 assert.equal(nodes.approval.open,false)
 run("state={sample:2,cloud:0,pending:{id:'new',kind:'close',title:'Another?'}};refresh()")
 assert.equal(nodes.approval.open,true)
})
test('an expired request says so and Ask again needs a new approval',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[];api=async(op,b)=>{sent.push([op,b]);return op==='command'?{pending:{id:'r'+sent.length,kind:'volume',title:'Set volume?'}}:{}};run('volume',40)")
 await settle()
 run("state={sample:1,cloud:0,pending:null,expired:'r1'};refresh()")
 assert.equal(nodes.approval.open,false)
 assert.equal(nodes.reply.textContent,'That request expired after 60 seconds. Nothing was done.')
 assert.equal(nodes.phase.textContent,'READY')
 run("refresh()")
 assert.equal(run("$('thread').children.filter(x=>x.className==='fileChoices').length"),1)
 const again=run("$('thread').children.find(x=>x.className==='fileChoices').children[0]")
 again.click();await settle()
 assert.equal(run('sent.length'),2)
 assert.equal(run("JSON.stringify([sent[1][1].kind,sent[1][1].value])"),'["volume",40]')
 assert.equal(nodes.approval.open,true)
 assert.equal(again.disabled,true)
})
test('a snapshot without a question asks for a plain description',async()=>{
 const {run}=panel();await settle()
 run("var sent=[];api=async(op,b)=>{sent.push([op,b]);return {}};setRoute('flash');previewFrame({frameId:'f',image:'pixels',count:1})")
 await settle()
 assert.equal(run('sent[0][1].value.text'),'Describe what is on this screen in two short sentences.')
 assert.doesNotMatch(run('captureOnce.toString()'),/error/)
})
test('a request that replaces an open one cannot be approved by the same click',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[];api=async(op,b)=>{sent.push(b.id);return {message:'ok'}};review({id:'vol',kind:'volume',title:'Volume?'});state={sample:1,cloud:0,pending:{id:'close',kind:'close',title:'Close?'}};refresh()")
 nodes.approve.click();await settle()
 assert.notEqual(run('sent[0]'),'close')
})
test('Ask again never repeats a different request',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[],n=0;queueReply=()=>{};api=async(op,b)=>{sent.push([op,b.value]);return op==='command'?{pending:{id:'r'+(++n),kind:'close',title:'Close?'}}:{message:'done'}};submit('close notepad')")
 await settle();nodes.approve.click();await settle()
 run("state={sample:1,cloud:0,pending:{id:'other',kind:'volume',title:'Volume?'}};refresh();state={sample:2,cloud:0,pending:null,expired:'other'};refresh()")
 assert.equal(run("$('thread').children.filter(x=>x.className==='fileChoices').length"),0)
 assert.equal(nodes.reply.textContent,'That request expired after 60 seconds. Nothing was done.')
})
test('every short way to say stop works at once in the page',async()=>{
 const {run,calls}=panel();await settle()
 for(const text of ['stop it','stop please','cancel that','never mind','enough','abort']){
  calls.length=0;run("submit('"+text+"')");await settle()
  assert.deepEqual(calls.map(c=>c[0]).filter(x=>x!=='/status'),['/cancel'],text)
 }
})
test('Undo appears only while something can be undone and asks NYX once',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("state={sample:1,cloud:0,undo:null};refresh()");assert.equal(nodes.undo.hidden,true)
 run("state={sample:2,cloud:0,undo:'the volume'};refresh()")
 assert.equal(nodes.undo.hidden,false);assert.equal(nodes.undo.title,'Undo the volume')
 calls.length=0;nodes.undo.click();await settle()
 const sent=calls.filter(c=>c[0]==='/command');assert.equal(sent.length,1);assert.equal(sent[0][1].value,'undo')
})
test('a quick step answers in place and a search opens Tasks',async()=>{
 const {run,nodes}=panel();await settle()
 const send=action=>run("view='home';latestPlan=null;api=async(op,b)=>op==='command'?{plan:{id:'"+action+"',done:true,outcome:'Finished "+action+".',steps:[{action:'"+action+"',state:'done',label:'x',detail:''}]}}:{};run('text','x')")
 send('save_note');await settle()
 assert.equal(run('view'),'home');assert.equal(nodes.reply.textContent,'Finished save_note.')
 send('find_file');await settle()
 assert.equal(run('view'),'tasks')
})
test('a finished timer is announced once and running timers count down',async()=>{
 const {run,nodes}=panel();await settle()
 run("var rung=0;chirp=()=>rung++;state={sample:1,cloud:0,rang:[],timers:[{label:'tea',left:65},{label:'',left:3700}]};refresh()")
 assert.equal(nodes.timers.textContent,'tea 01:05  ·  Timer 1:01:40')
 run("state={sample:2,cloud:0,rang:[{id:'1',label:'tea'}],timers:[]};refresh()")
 assert.equal(nodes.reply.textContent,'Tea is done.');assert.equal(nodes.timers.textContent,'');assert.equal(run('rung'),1)
 run("state={sample:3,cloud:0,rang:[],timers:[]};refresh()");assert.equal(run('rung'),1)
 run("review({id:'x',kind:'close',title:'Close?'});$('reply').textContent='Checking';state={sample:4,cloud:0,pending:{id:'x',kind:'close',title:'Close?'},rang:[{id:'2',label:''}],timers:[]};refresh()")
 assert.equal(nodes.approval.open,true);assert.equal(nodes.reply.textContent,'Checking')
})
test('a list made for opening says so',async()=>{
 const {run,calls}=panel();await settle()
 run("chooseFile([{id:'1',path:'a.pdf'}],'open')")
 assert.match(run("$('thread').children.at(-1).children[0].textContent"),/Choose one to open/)
})
test('a spelling question runs only after Yes and only once',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[];queueReply=()=>{};api=async(op,b)=>{sent.push([op,b.value]);return op==='command'?(b.value==='opne chrome'?{private:true,message:'Did you mean \"open chrome\"?',suggest:'open chrome'}:{message:'Chrome is open.'}):{}};submit('opne chrome')")
 await settle()
 assert.equal(run('sent.length'),1)
 const [yes,no]=run("$('thread').children.filter(x=>x.className==='fileChoices').at(-1).children")
 yes.click();await settle()
 assert.equal(run('sent.at(-1)[1]'),'open chrome');assert.equal(nodes.reply.textContent,'Chrome is open.')
 assert.equal(yes.disabled,true);assert.equal(no.disabled,true)
 run("submit('opne chrome')");await settle()
 run("$('thread').children.filter(x=>x.className==='fileChoices').at(-1).children[1]").click();await settle()
 assert.match(nodes.reply.textContent,/another way/);assert.equal(run('sent.length'),3)
})
test('the console dial visits every page in both directions',async()=>{
 const {run}=panel();await settle()
 run("$('blank').hidden=true;handleSerial('NX1 LINK')")
 const turn=way=>run("Object.keys(pages).map(()=>{handleSerial('NX1 "+way+"');return view}).join()")
 assert.equal(turn('NEXT'),'apps,tasks,control,activity,home')
 assert.equal(turn('PREV'),'activity,control,tasks,apps,home')
})
test('duplicate names let me choose a specific path before a separate approval',async()=>{
 const {nodes,run}=panel();await settle()
 await run("var sent=[];api=async(op,b)=>{sent.push([op,b]);return b.kind==='choose_file'?{pending:{id:'ok',kind:'plan',title:'Move to trash?'}}:{message:'Choose a path',private:true,choices:[{id:'x',path:'sample/notes.md'},{id:'y',path:'other/notes.md'}]}};run('text','delete it')")
 assert.equal(run('fileChoices.length'),2)
 const second=run('fileChoices[1]')
 assert.equal(second.children[1].textContent,'other/notes.md')
 second.click();await settle()
 assert.equal(run('sent.at(-1)[1].value'),'y')
 assert.equal(second.disabled,true)
 assert.equal(nodes.approval.open,true)
 assert.equal(run("sent.some(([op])=>op==='confirm')"),false)
 assert.equal(run('turns.length'),0)
})
test('Tasks sends only match identifiers for removal review',async()=>{
 const {nodes,run}=panel();await settle()
 run("show('tasks');latestPlan={id:'task',steps:[{state:'done',action:'find_file',label:'Find files',paths:['sample/notes.md']}]};renderSteps()")
 nodes.planSteps.children[0].children[2].children[0].children[1].click()
 await settle()
 assert.equal(run('approval.preview.plan'),'task')
 assert.equal(run('approval.preview.index'),0)
})

test('folder matches are numbered with Open folder instead of removal',async()=>{
 const {nodes,run,calls}=panel();await settle()
 run("show('tasks');latestPlan={id:'f',steps:[{state:'done',action:'find_folder',label:'Find a folder',paths:['Desktop/Example']}]};renderSteps()")
 const result=nodes.planSteps.children[0].children[2].children[0]
 assert.equal(result.children[0].textContent,'1. Desktop/Example')
 assert.equal(result.children[1].title,'Open folder')
 assert.equal(result.children[2].title,'Organize')
 result.children[1].click();await settle()
 assert.equal(calls.filter(([op])=>op==='/command').at(-1)[1].kind,'open_folder_match')
})

test('process table filters by service and sorts by CPU and hang state',async()=>{
 const {run,nodes}=panel();await settle()
 run("api=async op=>({processes:[{name:'idle',pid:20,depth:0,mb:22,cpu:null,threads:2,windows:0,hung:0},{name:'example',pid:44,parent:20,depth:1,mb:12,cpu:1.2,threads:2,windows:1,hung:1}],services:[{name:'svc',display:'Test',pid:44,state:'Running'}],errors:[]});switchApps('processes')")
 await settle()
 const rows=()=>nodes.processGrid.children[0].children[1].children
 assert.equal(rows().length,2)
 assert.equal(rows()[0].children[2].textContent,'-')
 assert.equal(rows()[1].children[0].style.paddingLeft,'28px')
 nodes.processSort.value='cpu';nodes.processSort.onchange()
 assert.equal(rows()[0].children[2].textContent,'1.2%')
 nodes.processFilter.value='svc';nodes.processFilter.oninput()
 assert.equal(rows().length,1)
 nodes.processFilter.value='';nodes.processSort.value='hung';nodes.processSort.onchange()
 assert.equal(rows().length,1)
 assert.equal(rows()[0].children[0].children.at(-1).textContent,'Not responding')
 nodes['apps-services'].click()
 assert.equal(rows()[0].children[3].textContent,'example')
 nodes.processSort.value='Stopped';nodes.processSort.onchange()
 assert.equal(rows().length,0)
})
test('unavailable service list shows Windows error and guest cannot open monitor',async()=>{
 const {run,nodes}=panel();await settle()
 run("var reads=0;api=async op=>{reads++;return {processes:[],services:[],errors:['Windows did not grant access to the service list.']}};switchApps('services')")
 await settle()
 assert.match(nodes.processStatus.textContent,/did not grant access/)
 run("state.guest=true;switchApps('processes')")
 assert.equal(run('appsView'),'windows')
 assert.equal(run('reads'),1)
})
test('window picker sends only the chosen window for review and disables stale choices',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("offerChoices({windowChoices:['Documents','Downloads'].map((title,i)=>({title,action:'close',id:'12-10-'+i,pid:12}))})")
 const buttons=nodes.thread.children.at(-1).children
 assert.match(buttons[1].title,/Downloads/)
 buttons[1].click();await settle()
 const commands=calls.filter(([op])=>op==='/command')
 assert.equal(commands.length,1)
 assert.equal(commands[0][1].value,'12-10-1')
 assert.equal(commands[0][1].kind,'close')
 assert.ok(buttons.every(b=>b.disabled))
 assert.ok(nodes.approval.open)
 assert.ok(!calls.some(([url])=>url==='/confirm'))
})
test('workspace selection sends the checked window to a display and waits for review',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("var oldApi=api;api=async (op,b)=>op==='workspaces'?{windows:[{id:'one',name:'editor',title:'Doc',pid:10,screen:1,state:'normal'}],screens:[[0,0,800,600],[800,0,1600,600]],groups:[]}:oldApi(op,b);switchApps('workspaces')")
 await settle()
 assert.ok(nodes.layoutMove.disabled)
 nodes['pick-one'].checked=true;nodes['pick-one'].onchange()
 nodes.layoutDisplay.value='2'
 assert.ok(!nodes.layoutMove.disabled)
 nodes.layoutMove.click();await settle()
 const cmd=calls.find(([op])=>op==='/command')[1]
 assert.equal(cmd.kind,'layout')
 assert.deepEqual(cmd.value.ids,['one'])
 assert.equal(cmd.value.screen,2)
 assert.ok(nodes.approval.open)
 nodes.deny.click();await settle()
 assert.ok(!calls.some(([op])=>op==='/confirm'))
})
test('app usage groups matching executable names without inventing missing CPU',async()=>{
 const {run,nodes}=panel();await settle()
 run("api=async()=>({processes:[{name:'Editor',pid:1,mb:22,cpu:1.2,threads:2,windows:1,hung:0},{name:'editor',pid:2,mb:8,cpu:null,threads:1,windows:2,hung:0}],services:[],errors:[]});switchApps('processes')")
 await settle()
 nodes.processSort.value='app';nodes.processSort.onchange()
 const rows=nodes.processGrid.children[0].children[1].children
 assert.equal(rows.length,1)
 assert.equal(rows[0].children[1].textContent,2)
 assert.equal(rows[0].children[2].textContent,'-')
 assert.equal(rows[0].children[3].textContent,'30 MB')
})
test('diagnostic report stays local and protected read waits for approval',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("var fallback=api;api=async(op,b)=>op==='diagnostics'?{titles:{health:'Health',events:'Events'},installed:true}:fallback(op,b);switchApps('diagnostics',{key:'events',title:'System events',errors:['Partial data'],rows:[['example','<button>Do not run</button>']]})")
 await settle()
 assert.equal(nodes.reportRows.children[0].children[1].textContent,'<button>Do not run</button>')
 nodes.adminReport.click();await settle()
 const cmd=calls.find(([op])=>op==='/command')[1]
 assert.equal(cmd.kind,'diagnostic')
 assert.deepEqual(cmd.value,{key:'events',admin:true})
 assert.ok(!JSON.stringify(cmd).includes('Do not run'))
 assert.ok(!calls.some(([op])=>op==='/confirm'))
})
test('uninstalled service leaves standard diagnostics accessible',async()=>{
 const {run,nodes}=panel();await settle()
 run("api=async()=>({titles:{health:'Health',hardware:'Hardware'},installed:false});switchApps('diagnostics')")
 await settle()
 nodes.reportType.value='hardware';nodes.reportType.onchange()
 assert.equal(nodes.adminReport.disabled,true)
 assert.ok(!nodes.readReport.disabled)
})
test('integrity check uses a local file and never sends it to the server',async()=>{
 const {run,calls}=panel();await settle()
 const count=calls.length
 const actual=await run("var example={size:3,arrayBuffer:async()=>new Uint8Array([97,98,99]).buffer};fileDigest(example,'')")
 assert.equal(actual.result,'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
 assert.equal((await run("fileDigest(example,'0'.repeat(64))")).match,false)
 assert.equal((await run("fileDigest(example,'"+actual.result+"')")).match,true)
 await assert.rejects(run("fileDigest(example,'bad')"))
 await assert.rejects(run("fileDigest({size:200000000},'')"))
 assert.equal(calls.length,count)
})
test('Super VL retry asks for a fresh approval without capturing or sending again automatically',async()=>{
 const {run,calls,nodes}=panel();await settle()
 const original=calls.length
 run("offerSnapshotRetry({text:'question',image:'fixture',provider:'nvidia'},5)")
 assert.equal(nodes.retrySnapshot.disabled,true)
 nodes.retrySnapshot.click()
 assert.equal(calls.length,original)
 nodes.retrySnapshot.disabled=false
 nodes.retrySnapshot.click();await settle()
 assert.equal(calls.find(([op])=>op==='/command')[1].value.image,'fixture')
 assert.equal(nodes.approval.open,true)
 assert.ok(!calls.some(([op])=>op==='/confirm'))
 assert.equal(run('retrySnapshot'),null)
})
test('Stop clears pending Super VL retry',async()=>{
 const {run,nodes}=panel();await settle()
 run("offerSnapshotRetry({text:'question',image:'fixture'},5);interrupt()")
 assert.equal(run('retrySnapshot'),null)
 assert.ok(nodes.retrySnapshot.disabled)
})
test('a failed image can go to Flash only after another review',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("offerSnapshotRetry({text:'Read this error',image:'frame',provider:'nvidia'},120)")
 nodes.retryFlash.click();await settle()
 const cmd=calls.find(([op])=>op==='/command')[1]
 assert.deepEqual(cmd.value,{image:'frame',text:'Read this error',provider:'flash'})
 assert.ok(nodes.approval.open)
 assert.ok(!calls.some(([op])=>op==='/confirm'))
 assert.equal(run('retrySnapshot'),null)
})
test('swap provider from preview and read text locally without approval or model history',async()=>{
 const {run,nodes,calls}=panel();await settle()
 run("review({id:'s',kind:'cloud',preview:{image:'fixture',text:'What?',provider:'nvidia'}})")
 nodes.swapVision.click();await settle()
 assert.equal(calls.find(([op])=>op==='/command')[1].value.provider,'flash')
 assert.equal(nodes.swapVision.textContent,'Review with Super VL')
 run("var requests=[];api=async(op,b)=>{requests.push([op,b]);return {localText:'open Chrome',private:true,message:'Read'}}")
 nodes.localRead.click();await settle()
 assert.equal(run('requests.length'),1)
 assert.equal(run('requests[0][1].kind'),'screen_text')
 assert.equal(run('requests[0][1].value'),'fixture')
 assert.equal(run('turns.length'),0)
 assert.equal(nodes.thread.children.at(-1).children.at(-1).textContent,'open Chrome')
 assert.ok(!calls.some(([op])=>op==='/confirm'))
})
test('back to app uses a local toggle and does not send chat',async()=>{
 const {nodes,calls}=panel();await settle()
 nodes.switchApp.click();await settle()
 assert.ok(calls.some(([url])=>url==='/toggle'))
 assert.ok(!calls.some(([url])=>url==='/command'))
})

test('window acknowledgements survive delayed packets as one continuous clip at 24 kHz',async()=>{
 const {run}=panel();await settle()
 run("var played=[],clock=1,packets=[],ended=false;outputContext={state:'running',get currentTime(){return clock},createBuffer(n,count,hz){let data=new Float32Array(count);return {duration:count/hz,hz,data,getChannelData:()=>data}},createBufferSource(){return {connect(){},stop(){this.stopped=true},start(t){played.push({t,source:this,ended})}}}};fetch=async()=>({ok:true,body:{getReader:()=>({read:async()=>{clock+=.08;if(packets.length)return {value:packets.shift()};ended=true;return {done:true}}})}})")
 for(const phrase of ['Window minimized.','Window maximized.','Window restored.']){
  run("played=[];ended=false;packets=Array.from({length:60},()=>new Uint8Array(801).fill(1));answer("+JSON.stringify(phrase)+")")
  await settle()
  assert.equal(run('played.length'),1)
  assert.ok(run('played[0].ended && played[0].t>=clock+.05'))
  assert.equal(run('played[0].source.buffer.data.length'),24030)
  assert.equal(run('played[0].source.buffer.hz'),24000)
  run('played[0].source.onended()')
 }
 // A streamed answer must start before EOF, resist jitter and preserve every sample.
 run("played=[];ended=false;packets=Array.from({length:120},()=>new Uint8Array(960));fetch=async()=>({ok:true,body:{getReader:()=>({read:async()=>{clock+=packets.length%5===0?.065:.002;if(packets.length)return {value:packets.shift()};ended=true;return {done:true}}})}});answer('Here is a longer answer that should still stream sentence by sentence.')")
 await settle()
 assert.ok(run('!played[0].ended && played.length<60'))
 assert.ok(run('played.slice(1).every((p,i)=>Math.abs(p.t-played[i].t-played[i].source.buffer.duration)<1e-8)'))
 assert.equal(run('played.reduce((n,p)=>n+p.source.buffer.data.length,0)'),57600)
 run('interrupt()')
 assert.ok(run('played.every(p=>p.source.stopped)'))
})
test('Stop during a buffered window reply discards all late samples',async()=>{
 const {run}=panel();await settle()
 run("var starts=0,release,first=true;outputContext={state:'running',currentTime:1,createBuffer(){return {duration:.01,getChannelData:()=>new Float32Array(2)}},createBufferSource(){return {connect(){},start(){starts++},stop(){}}}};fetch=async url=>url==='/speech'?{ok:true,body:{getReader:()=>({read:async()=>{if(first){first=false;return {value:new Uint8Array(4)}}return new Promise(ok=>release=ok)}})}}:{ok:true,json:async()=>({})};answer('Window minimized.')")
 await settle();run('interrupt();release({done:true})');await settle()
 assert.equal(run('starts'),0)
 assert.ok(run('!playback && !talking'))
})

test('an action chosen by the AI shows every kind of result',async()=>{
 const {run,nodes}=panel();await settle()
 run("var said=[],reply;queueReply=(...a)=>said.push(a[0]);api=async op=>op==='resolve'?reply:{};var job=()=>({id:'j',flow:flow.seq,question:'x',t:0})")
 // A task that runs at once, for example a folder search.
 run("reply={plan:{id:'p1',done:true,outcome:'Found the folder at C:/x',steps:[{action:'find_folder',state:'done',label:'Find',detail:'',paths:[]}]}};resolveAction(job())");await settle()
 assert.match(nodes.reply.textContent,/Found the folder/);assert.equal(run('said.at(-1)'),'The results are on the screen.')
 run("reply={private:true,message:'Which one?',say:'Please choose one on the screen.',choices:[{id:'1',path:'C:/a'}],purpose:'open'};resolveAction(job())");await settle()
 assert.equal(run("fileChoices.length>0"),true);assert.equal(run('said.at(-1)'),'Please choose one on the screen.')
 run("reply={private:true,message:'Secret title',section:'windows'};resolveAction(job())");await settle()
 assert.equal(run("said.some(x=>/Secret/.test(x))"),false)
 // Nothing at all must never crash the page.
 run("reply={};resolveAction(job())");await settle()
 assert.equal(nodes.reply.textContent,'Done.')
})
test('private details are never spoken, but NYX does not go silent',async()=>{
 const {run}=panel();await settle()
 run("var said=[];queueReply=(...a)=>said.push(a[0]);api=async op=>op==='command'?reply:{};var reply={private:true,message:'Opened diary.txt',say:'Opened it.'};submit('open my diary')");await settle()
 assert.equal(run('said.join()'),'Opened it.')
 run("api=async op=>{if(op==='command')throw Error('No file diary.txt');return {}};submit('open my diary')");await settle()
 assert.equal(run('said.at(-1)'),'That did not work. The reason is on the screen.')
 run("api=async op=>op==='command'?{pending:{id:'q',kind:'close',title:'Close diary?'},say:'I need your approval first.'}:{};submit('close it')");await settle()
 assert.equal(run('said.at(-1)'),'I need your approval first.');assert.equal(run('approval.id'),'q')
})
test('typing opens the voice connection early, once, and never while muted or offline',async()=>{
 const {run}=panel();await settle()
 run("var warm=0;api=async op=>{if(op==='warm')warm++;return {}};warmed=-Infinity;prefs.offline=true;warmVoice();prefs.offline=false;voiceMuted=true;warmVoice();voiceMuted=false")
 assert.equal(run('warm'),0)
 run('warmVoice();warmVoice();warmVoice()');assert.equal(run('warm'),1)
})
test('a window of an administrator app gives the real reason',async()=>{
 const {run,nodes}=panel();await settle()
 run("queueReply=()=>{};var why='This app runs as administrator. Use your mouse.';api=async op=>{if(op==='command')throw Error(why);return {}};run('window_frame',{id:'1',title:'x'})");await settle()
 assert.match(nodes.reply.textContent,/runs as administrator/)
 run("why='Probe failed';run('window_frame',{id:'1',title:'x'})");await settle()
 assert.match(nodes.reply.textContent,/Window capture unavailable/)
})
test('a long answer says that the rest is on the screen',async()=>{
 const {run}=panel();await settle()
 run("var lines=[];fishSentence=(q,t)=>{lines.push(t);q.busy=false;drain(q)};queueReply(Array.from({length:12},(_,i)=>'Sentence number '+(i+1)+' is here.').join(' '),true)")
 const text=run("lines.join(' ')")
 assert.match(text,/number 8 is here/);assert.doesNotMatch(text,/number 9 /);assert.match(text,/The rest is on the screen\.$/)
 run("playback=null;lines=[];queueReply(Array.from({length:8},(_,i)=>'Sentence '+(i+1)+'.').join(' '),true)")
 assert.doesNotMatch(run("lines.join(' ')"),/rest is on/)
})

test('local inspection, reviewed typing and monitoring stay in this tab and out of speech and history',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[],spoken=[];queueReply=(...args)=>spoken.push(args);api=async(op,b)=>{sent.push([op,b]);if(op==='watch')return {done:true,message:'sample.zip appeared and stabilized.'};if(op==='confirm')return {message:'Verified.',private:true};if(b?.value==='inspect Chrome')return {inspection:true,localText:'1. Button / Next',private:true,message:'Local view'};if(b?.value==='watch my downloads')return {watch:'fixture',message:'Watching',private:true};return {pending:{kind:'interaction',id:'form',details:{rows:[{label:'Edit',value:'Search'}]},preview:'draft content'}}};submit('inspect Chrome')")
 await settle()
 assert.equal(run('turns.length'),0)
 assert.equal(run('spoken.length'),0)
 run("submit('fill Search in Chrome with draft content')");await settle()
 assert.equal(nodes.preview.hidden,false)
 assert.equal(nodes.preview.textContent,'draft content')
 nodes.approve.click();await settle()
 assert.equal(run("sent.find(x=>x[0]==='confirm')[1].tab===tabId"),true)
 run("submit('watch my downloads')");await settle()
 await run("pollWatch('fixture')")
 assert.equal(run('activeWatch'),null)
 assert.equal(run("sent.find(x=>x[0]==='watch')[1].tab===tabId"),true)
 assert.equal(run('spoken.length'),0)
 assert.equal(run('turns.length'),0)
})
test('late watch report cannot revive a stopped conversation',async()=>{
 const {run}=panel();await settle()
 run("var finishWatch;api=async(op,b)=>op==='watch'?new Promise(resolve=>finishWatch=resolve):{};startWatch('test');pollWatch('test')")
 await settle()
 run("interrupt();finishWatch({done:true,message:'Late notice'})")
 await settle()
 assert.equal(run('activeWatch'),null)
 assert.equal(run("$('reply').textContent"),'Stopped.')
})

test('Share snapshot links one window, retains the private preview and requires separate click approval',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[];state.apps=[{name:'fixture',canArrange:true,id:'w',title:'Example'}];api=async(op,b)=>{sent.push([op,b]);if(op==='command'&&b.kind==='window_frame')return {frameId:'bound',image:'pixels',count:2};if(op==='command'&&b.kind==='cloud')return {pending:{kind:'cloud',id:'vision',preview:b.value}};if(op==='command'&&b.kind==='snapshot_local')return {private:true,message:'Local'};if(op==='command')return {pending:{kind:'interaction',id:'action',frameId:'bound',frameBox:[5,10,20,12],details:{rows:[{label:'Button',value:'Next'}]}}};return {private:true,message:'Verified'}}")
 nodes.snapshot.click();await settle()
 assert.ok(nodes.framePicker.open)
 nodes.frameWindow.value='w'
 nodes.frameCapture.click();await settle();await settle()
 assert.equal(nodes.image.src,'pixels')
 assert.equal(nodes.keepLocal.hidden,false)
 assert.equal(run("sent.filter(x=>x[0]==='confirm').length"),0)
 assert.equal(run("Object.keys(sent[1][1].value).sort().join()"),'image,provider,text')
 nodes.keepLocal.click();await settle()
 run("submit('press the button on the left in the snapshot')");await settle()
 assert.equal(run('sent.at(-1)[1].frameId'),'bound')
 assert.ok(!run('JSON.stringify(sent.at(-1)).includes("pixels")'))
 assert.equal(nodes.frameMarker.hidden,false)
 assert.equal(nodes.frameMarker.style.left,'5%')
 assert.equal(nodes.frameMarker.style.height,'12%')
 assert.equal(nodes.approval.open,true)
 nodes.approve.click();await settle()
 assert.equal(run("sent.filter(x=>x[0]==='confirm').length"),1)
 assert.equal(run("linkedFrame"),null)
})
test('Stop clears an in-memory snapshot and disables approval of an unmatched image',async()=>{
 const {run,nodes}=panel();await settle()
 run("linkFrame({frameId:'a',image:'fixture',count:1});interrupt();review({kind:'interaction',id:'stale',frameId:'a',frameBox:[10,10,10,10]})")
 assert.equal(run('linkedFrame'),null)
 assert.ok(nodes.frameMarker.hidden)
 assert.ok(nodes.approve.disabled)
})


test('the window link survives a reviewed vision answer but image pixels never enter its follow-up',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[];api=async(op,b)=>{sent.push([op,b]);if(op==='confirm')return {job:'vision',version:1};if(b?.kind==='cloud')return {pending:{id:'pic',kind:'cloud',preview:b.value}};if(b?.kind==='text')return {message:'Check controls.',private:true};return {}};previewFrame({frameId:'test-frame',image:'fake-png',count:2})")
 await settle()
 nodes.approve.click();await settle()
 run("state={version:1,answer:{id:'vision',text:'There are two buttons.',done:true,ms:70}};refresh();submit('press the button on the left of the snapshot')")
 await settle()
 const b=run("sent.filter(([op,b])=>op==='command'&&b.kind==='text').at(-1)[1]")
 assert.equal(b.frameId,'test-frame')
 assert.match(b.history.at(-1),/two buttons/)
 assert.doesNotMatch(JSON.stringify(b),/fake-png/)
 nodes.fresh.click();await settle()
 assert.equal(run('linkedFrame'),null)
})

test('ordinary chat survives a vision question without sending it with the image',async()=>{
 const {run,nodes}=panel();await settle()
 run("var sent=[];api=async(op,b)=>{sent.push([op,b]);if(op==='confirm')return {job:'vision',version:1};if(b?.kind==='cloud')return {pending:{id:'pic',kind:'cloud',preview:b.value}};return {}};for(let i=0;i<22;i++)rememberTurn({question:'Python '+i,selected:'flash'},'Answer '+i);previewFrame({frameId:'abc',image:'fixture',count:1})")
 await settle()
 assert.equal(run('turns.length'),40)
 assert.equal(run('turns[0]'),'Python 2')
 assert.doesNotMatch(run('JSON.stringify(sent[0][1].value)'),/Python/)
 nodes.approve.click();await settle()
 run("state={version:1,answer:{id:'vision',text:'Profile picker.',done:true,ms:70}};refresh();submit('go back to that Python example')")
 await settle()
 const b=run("sent.filter(([op,b])=>op==='command'&&b.kind==='text').at(-1)[1]")
 assert.equal(b.previousProvider,'nvidia')
 assert.equal(b.history[0],'Python 3')
 assert.equal(b.history.at(-1),'[Earlier snapshot] Profile picker.')
 assert.doesNotMatch(JSON.stringify(b),/fixture/)
 nodes.fresh.click();await settle()
 assert.equal(run('turns.length'),0)
})
test('fill typed before sharing a window goes directly to local command review',async()=>{
 const {run,nodes}=panel();await settle()
 nodes.prompt.value='fill the search box with youtube.com'
 run("var sent=[];api=async(op,b)=>{sent.push([op,b]);return {message:'Review',private:true}};previewFrame({frameId:'abc',image:'fixture',count:1})")
 await settle()
 const b=run("sent.find(([op])=>op==='command')[1]")
 assert.equal(b.frameId,'abc')
 assert.equal(b.kind,'text')
 assert.equal(b.value,'fill the search box with youtube.com')
 assert.doesNotMatch(JSON.stringify(b),/fixture/)
})
test('Hi plays one complete greeting at native speed after erratic network delivery',async()=>{
 const {run}=panel();await settle()
 run(`var requests=[],played=[],clock=1,end=false,packets=80
 outputContext={state:'running',get currentTime(){return clock},createBuffer(n,count,hz){
  const data=new Float32Array(count);return {duration:count/hz,hz,data,getChannelData:()=>data}
 },createBufferSource(){return {connect(){},stop(){},start(t){played.push({t,end,source:this})}}}}
 fetch=async(url,o)=>{
  requests.push(JSON.parse(o.body).text)
  return {ok:true,body:{getReader:()=>({read:async()=>{
   clock+=packets%3===0?.14:.025
   if(packets-->0)return {value:new Uint8Array(1201)}
   end=true;return {done:true}
  }})}}
 }
 api=async()=>({message:"Hello, NitroCrack. I'm listening."})
 submit("Hi")`)
 await settle()
 assert.deepEqual([...run('requests')],["Hello, NitroCrack. I'm listening."])
 assert.equal(run('played.length'),1)
 assert.ok(run('played[0].end && played[0].source.buffer.hz===24000 && played[0].source.buffer.data.length===48040'))
 run("played[0].source.onended();packets=80;end=false;played=[];answer('This sentence is long enough to test a sustained slow voice connection without gaps.')")
 await settle()
 assert.equal(run('played.length'),1)
 assert.ok(run('played[0].end && played[0].source.buffer.data.length===48040'))
 run("played[0].source.onended()")
 assert.ok(run('!playback&&!talking'))
})
test('Fish rate limits are explained and the next greeting can speak without a reload',async()=>{
 const {run,nodes}=panel();await settle()
 run(`var attempts=0,source
 outputContext={state:'running',currentTime:1,createBuffer(){return {duration:1,getChannelData:()=>new Float32Array(24000)}},
  createBufferSource(){return source={connect(){},start(){},stop(){}}}}
 fetch=async()=>{
  if(++attempts===1)return {ok:false,json:async()=>({voiceIssue:'limit',error:'secret upstream message'})}
  let packet=true
  return {ok:true,body:{getReader:()=>({read:async()=>{if(packet){packet=false;return {value:new Uint8Array(48000)}}return {done:true}}})}}
 }
 answer("Hello, NitroCrack. I'm listening.")`)
 await settle()
 assert.match(nodes.speakTime.textContent,/rate limit/)
 assert.doesNotMatch(nodes.speakTime.textContent,/secret/)
 assert.ok(run('attempts===1&&!playback'))
 run("answer('Notepad is open.',true,performance.now())");await settle()
 assert.ok(run('attempts===2&&talking'))
 assert.match(nodes.speakTime.textContent,/First audio/)
 run('source.onended()')
 assert.ok(run('!playback&&!talking'))
})
test('short streamed greeting waits for the complete phrase and never repeats',async()=>{
 const {run}=panel();await settle()
 run("var lines=[];fishSentence=(q,t)=>{lines.push(t);q.busy=false;drain(q)};queueReply('Hello, NitroCrack. I',false);queueReply('Hello, NitroCrack. I',false)")
 assert.equal(run("lines.length"),0)
 run("queueReply('Hello, NitroCrack. I am listening.',true)")
 assert.deepEqual([...run("lines")],['Hello, NitroCrack. I am listening.'])
})
test('a verified launch retires an older snapshot and reviews the next local click without sharing',async()=>{
 const {run,nodes}=panel();await settle()
 run(`var sent=[]
 linkFrame({frameId:'previous',image:'private-pixels',count:1})
 api=async(op,b)=>{
  sent.push({op,b})
  if(b.value==='open chrome')return {localTarget:true,message:'Chrome is open.'}
  if(b.value==='click on Omar')return {pending:{kind:'interaction',id:'picker',title:'Activate control in chrome?',details:{rows:[{label:'Button',value:'Open Omar profile'}]}}}
  return {private:true,message:'Control changed.'}
 }
 queueReply=()=>{}
 submit('open chrome')`)
 await settle()
 assert.equal(run('linkedFrame'),null)
 run("submit('click on Omar')");await settle()
 assert.equal(nodes.approval.open,true)
 assert.equal(nodes.approve.disabled,false)
 assert.equal(run('sent[1].b.frameId'),undefined)
 assert.equal(run('sent[1].b.tab'),run('sent[0].b.tab'))
 assert.equal(run('sent.length'),2)
 assert.doesNotMatch(run('JSON.stringify(sent)'),/private-pixels|window_frame|snapshot_local/)
 nodes.approve.click();await settle()
 assert.equal(run('sent[2].op'),'confirm')
 assert.equal(run('sent[2].b.id'),'picker')
 assert.equal(run('turns.length'),0)
})
