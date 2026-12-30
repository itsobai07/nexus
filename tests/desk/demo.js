/* Only in the demo: says what is pretended, and offers the recorded wishes. */
const DEMO_SAYS=[]/* filled in by bench.py */
askPin=()=>{}      // nobody has to choose a PIN for looking at it
const demoBox=el('aside','glass');demoBox.id='demo';demoBox.setAttribute('aria-label','Demo')
demoBox.append(el('h2','','This is a demo'),el('p','','The files, the websites and the mailbox are invented, and nothing touches your PC. Choose a wish: NYX plays a run of the real AI again, and every step really happens on the pretend PC.'),...DEMO_SAYS.map(t=>press1('pill',t,()=>tell1(t))),el('small','','Cards ask as in the real NEXUS. Press the button, or press Cancel and see what he does.'))
document.body.append(demoBox)
each.push(()=>{const on=who==='owner'&&show.place==='desk'&&!front&&!job1&&!card1;if(demoBox.hidden===on)demoBox.hidden=!on})
