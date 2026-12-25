let port,heartbeat=0,mode=null,serialTimer,reader
function blackout(){held=false;interrupt();expand(false);$('blank').hidden=false}
$('resume').onclick=()=>{if(!port||mode)$('blank').hidden=true}
function handleSerial(line){
 const cmd=serialEvent(line)
 if(!cmd)return
 if(cmd==='cancel'){
   if(line==='NX1 BLACKOUT'){if(mode||$('blank').hidden)blackout();mode=null}
   else{held=false;interrupt();if(line==='lost')mode=null}
   return
 }
 if(['LOCAL','LINK','TV'].includes(cmd)){
    if(mode&&cmd!==mode)interrupt()
    heartbeat=Date.now();mode=cmd;return
 }
 if(!mode||!$('blank').hidden||Date.now()-heartbeat>1800)return
 if(cmd==='MIC'){if(held)finish();else listen();return}
 if(cmd==='ACCEPT'&&approval){$('approve').click();return}
 if(approval)return
 if(cmd==='SEND'){if(held)finish();else $('compose').requestSubmit()}
 if(cmd==='PRESS')expand($('thread').hidden)
 if(cmd==='NEXT'||cmd==='PREV'){let keys=Object.keys(pages);show(keys[(keys.indexOf(view)+(cmd==='NEXT'?1:keys.length-1))%keys.length])}
}
async function connectController(){
 if(!navigator.serial)return answer('Web Serial requires desktop Edge or Chrome.',false)
 if(port){await reader?.cancel();return}
 try{
 port=await navigator.serial.requestPort()
 await port.open({baudRate:115200});reader=port.readable.getReader()
 note('ESP32 attached');const decoder=new TextDecoder();let buffer=''
 serialTimer=setInterval(()=>{if(mode&&Date.now()-heartbeat>2000)handleSerial('lost')},300)
 while(true){
 const {done,value}=await reader.read();if(done)break
 const lines=(buffer+decoder.decode(value,{stream:true})).split('\n');buffer=lines.pop().slice(-60)
 for(let line of lines)handleSerial(line.trim())
 }
 }catch{note('Controller not connected')}
 finally{clearInterval(serialTimer);handleSerial('lost');reader?.releaseLock();reader=null;try{await port?.close()}catch{}port=null}
}
