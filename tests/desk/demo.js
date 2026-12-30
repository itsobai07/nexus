/* Only in the demo: says what is pretended, and offers the recorded wishes. */
const DEMO_SAYS=[]/* filled in by bench.py */
askPin=()=>{}      // nobody has to choose a PIN for looking at it
const demoBox=el('aside','glass');demoBox.id='demo';demoBox.setAttribute('aria-label','Demo')
demoBox.append(el('h2','','This is a demo'),el('p','','The files, websites and mailbox are invented, and nothing touches your PC. Choose a wish: NYX plays a recorded run of the real AI.'),...DEMO_SAYS.map(([title,said])=>{const b=press1('pill',title,()=>tell1(said));b.title=said;return b}),el('small','','When a card asks, press its button. Or press Cancel and see what he does.'))
/* A wish opens windows, and they cover the list. This closes them and brings it back. */
const demoBack=press1('pill','Other wishes',()=>{for(const w of[...wins.values()])shut(w);moreEl.replaceChildren();stepsEl.replaceChildren();document.body.classList.remove('talking1')});demoBack.id='demo-back'
document.body.append(demoBox,demoBack)
each.push(()=>{const on=who==='owner'&&show.place==='desk'&&!front&&!job1&&!card1;if(demoBox.hidden===on)demoBox.hidden=!on;const back=who==='owner'&&show.place==='desk'&&!!front&&!job1&&!card1;if(demoBack.hidden===back)demoBack.hidden=!back})
