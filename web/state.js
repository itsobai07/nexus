class Flow {
  constructor(){this.seq=0}
  next(){return ++this.seq}
  valid(id){return id===this.seq}
  cancel(){this.seq++}
  pause(){this.cancel()}
}
function serialEvent(line){
 if(['lost','NX1 BLACKOUT','NX1 DENY'].includes(line))return 'cancel'
 return /^NX1 (MIC|SEND|ACCEPT|LOCAL|TV|LINK|NEXT|PREV|PRESS)$/.test(line)?line.slice(4):null
}
if(typeof module!=='undefined')module.exports={Flow,serialEvent}
