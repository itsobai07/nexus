// Build an allowlisted subset of Markdown with DOM nodes. Never insert model HTML.
function inline(parent,text){
 const parts=text.split(/(\x60[^\x60\n]+\x60|\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))/g)
 for(const part of parts){
  const link=part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/)
  if(link){
   const a=el('a','',link[1]);a.href=link[2];a.target='_blank';a.rel='noopener noreferrer';parent.append(a)
  }else if(part.startsWith('**')&&part.endsWith('**')&&part.length>4)parent.append(el('strong','',part.slice(2,-2)))
  else if(part.startsWith('*')&&part.endsWith('*')&&part.length>2)parent.append(el('i','',part.slice(1,-1)))
  else if(part.startsWith('\x60')&&part.endsWith('\x60')&&part.length>2)parent.append(el('code','',part.slice(1,-1)))
  else parent.append(part)
 }
}
function rich(text){
 const box=el('div','rich');box.dir='auto'
 const lines=text.replace(/\r\n?/g,'\n').split('\n')
 let list=null,table=null
 for(let i=0;i<lines.length;i++){
  const line=lines[i],heading=line.match(/^#{1,6}\s+(.+)/),item=line.match(/^\s*(?:[-*+]|\d+\.)\s+(.+)/)
  if(!item)list=null
  if(!line.trim().startsWith('|'))table=null
  if(/^\s*(?:\*\*)?copy code(?:\*\*)?\s*$/i.test(line)&&/^\s*(?:\x60{3}|~~~)/.test(lines[i+1]||''))continue
  const fence=line.match(/^\s*(\x60{3,}|~{3,})/)
  if(fence){
   const block=[]
   while(++i<lines.length&&!lines[i].trimStart().startsWith(fence[1]))block.push(lines[i])
   const source=block.join('\n'),pre=el('pre','',source);pre.dir='ltr'
   const copy=btn('Copy code','',async()=>{try{await navigator.clipboard.writeText(source);copy.textContent='Copied'}catch{copy.textContent='Select code to copy'}})
   box.append(copy,pre)
  }else if(item){
   if(!list){list=el(/^\s*\d/.test(line)?'ol':'ul');box.append(list)}
   const li=el('li');inline(li,item[1]);list.append(li)
  }else if(line.trim().startsWith('|')&&line.trim().endsWith('|')){
   if(/^[|:\s-]+$/.test(line))continue
   const first=!table
   if(first){table=el('table');box.append(table)}
   const tr=el('tr')
   for(const cell of line.trim().slice(1,-1).split('|')){
    const td=el(first?'th':'td');inline(td,cell.trim());tr.append(td)
   }
   table.append(tr)
  }else if(line.trim()){
   const node=el(heading?'h3':'p')
   inline(node,heading?heading[1]:line)
   box.append(node)
  }
 }
 return box
}
function plainSpeech(text){
 return text.replace(/\x60{3}[\s\S]*?(?:\x60{3}|$)/g,'')
  .replace(/^\s*\|.*$/gm,'').replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g,'$1')
  .replace(/https?:\/\/\S+/g,'').replace(/^\s*(?:#{1,6}|[-*+]|\d+\.)\s+/gm,'')
  .replace(/[*\x60]/g,'').replace(/\s+/g,' ').trim()
}
function summary(text){
 return plainSpeech(text)||'Details are in the transcript.'
}
function arabic(text){return /[\u0600-\u06ff\u0750-\u077f]/.test(text)}
function money(micro){return '$'+(micro/1000000).toFixed(6)}
function showMemory(){
 if(state.guest)return
 const dialog=$('memoryDialog'),fields=$('memFields')
 fields.replaceChildren()
 api('memory').then(data=>{
  const inputs={}
  for(const name of ['preferences','projects','study','apps','facts','routines']){
   const label=el('label','',name),input=el('textarea')
   input.value=(data[name]||[]).join('\n');input.dir='auto'
   label.append(input);fields.append(label);inputs[name]=input
  }
  $('memoryStatus').textContent='Local only · One note per line. Leave a line out to remove it.'
  $('memSave').onclick=async()=>{
   const save={}
   for(const [name,input] of Object.entries(inputs)){
    const entries=input.value.split('\n').map(t=>t.trim()).filter(Boolean)
    if(entries.length)save[name]=entries
   }
   try{await api('memory',{save});dialog.close();note('Local memory saved')}
   catch(e){$('memoryStatus').textContent=e.message}
  }
  $('memErase').onclick=()=>{for(const input of Object.values(inputs))input.value='';$('memoryStatus').textContent='Press Save to erase all notes, or Cancel to keep them.'}
  $('memClose').onclick=()=>dialog.close()
  dialog.showModal()
 }).catch(e=>answer(e.message,false))
}
