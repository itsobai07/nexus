let scale=1,spin=true,angle=0;
const coasts=[
[[-17,15],[-10,30],[0,36],[11,37],[32,31],[43,12],[51,11],[42,-3],[39,-16],[26,-35],[16,-31],[11,-12],[8,4],[-5,6]],
[[-10,36],[-9,44],[0,46],[7,55],[20,57],[9,61],[24,71],[43,66],[61,69],[66,74],[104,77],[135,71],[173,66],[160,52],[144,58],[133,46],[123,39],[121,24],[108,19],[105,6],[99,12],[91,23],[80,8],[70,23],[60,26],[51,28],[43,38],[28,42],[29,36],[20,41],[15,37],[10,44],[2,42]],
[[34,31],[50,28],[57,22],[45,13]],[[111,-13],[134,-11],[141,-16],[151,-25],[145,-38],[127,-32],[114,-35]],[[44,-14],[50,-12],[47,-25],[43,-23]],
[[-81,9],[-66,12],[-49,3],[-35,-6],[-53,-33],[-69,-55],[-75,-25],[-82,-5]],
[[-168,65],[-150,72],[-110,70],[-78,74],[-58,51],[-81,28],[-88,30],[-83,10],[-101,18],[-122,39],[-130,54]],
[[-55,60],[-70,78],[-30,84],[-17,71]], [[-8,50],[-5,59],[2,52]],[[130,31],[141,44],[142,37]],[[95,5],[105,0],[116,-9],[105,-6]],[[108,4],[117,7],[118,-4],[111,-3]]]
function land(x,y){return coasts.some(poly=>{let hit=false,j=poly.length-1;for(let i=0;i<poly.length;j=i++){let [a,b]=poly[i],[n,m]=poly[j];if((b>y)!=(m>y)&&x<(n-a)*(y-b)/(m-b)+a)hit=!hit}return hit})}
let pts=[]
for(let y=-80;y<85;y+=1.24)for(let x=-180;x<180;x+=1.24/Math.cos(y*Math.PI/180))if(land(x,y))pts.push([x,y])
let earth=$('earth'),ctx=earth.getContext('2d')
function draw(t){
 let w=earth.clientWidth,h=earth.clientHeight
 if(!w||!h)return
 let sc=Math.min(2,devicePixelRatio),rad=Math.min(w*.32,h*.39)*scale,c=ctx
 if(earth.width!==Math.floor(w*sc)||earth.height!==Math.floor(h*sc)){earth.width=w*sc;earth.height=h*sc}
 c.setTransform(sc,0,0,sc,0,0);c.clearRect(0,0,w,h);c.translate(w*.5,h*.51)
 let pi=Math.PI,d=pi/180,lon=32+angle+(reduce?0:Math.sin(t/17500)*45),tilt=23*d
 function proj(x,y){let a=(x-lon)*d,b=y*d,z=Math.cos(a)*Math.cos(b);return [Math.sin(a)*Math.cos(b)*rad,(z*Math.sin(tilt)-Math.sin(b)*Math.cos(tilt))*rad,z*Math.cos(tilt)+Math.sin(b)*Math.sin(tilt)]}
 function ring(r,col,start=0,end=2*pi){c.beginPath();c.arc(0,0,r,start,end);c.strokeStyle=col;c.stroke()}
 let grad=c.createRadialGradient(-rad*.35,-rad*.45,0,0,0,rad);grad.addColorStop(0,'#344e30');grad.addColorStop(.83,'#141f17');grad.addColorStop(1,'#233b26')
 ring(rad,'#93ba72');c.fillStyle=grad;c.fill()
 c.strokeStyle='#83b95b75';c.lineWidth=.6;c.beginPath()
 for(let i=-180;i<=180;i+=15)for(let j=0;j<2;j++){
 if(j&&Math.abs(i)>75)continue
 let first=true
 for(let k=j?-180:-90;k<=(j?180:90);k+=3){
 let [x,y,z]=proj(j?k:i,j?i:k)
 if(z<0){first=true;continue}if(first)c.moveTo(x,y);else c.lineTo(x,y);first=false
 }}
 c.stroke()
 c.fillStyle='#c2ff92'
 for(let p of pts){let [x,y,z]=proj(...p);if(z<0)continue
 let s=Math.max(1,rad*.014);c.globalAlpha=.3+.63*z;c.fillRect(x,y,s,s)}
 c.globalAlpha=1;c.lineWidth=1
 ring(rad+11,'#839e6966');ring(rad+17,'#80986444')
 ring(rad+17,'#fe8b44',3.35,4.4);ring(rad+17,'#fe8b44',.15,.57)
 for(let i=0;i<120;i++){c.save();c.rotate(i*pi/60);c.fillStyle=i%15?'#9cb47888':'#ff8b42';c.fillRect(rad+7,0,i%5?2:6,1);c.restore()}
 for(let side of [-1,1]){
 c.fillStyle='#879a7280'
 for(let i=-11;i<=11;i++)c.fillRect(side*(w*.5-22),i*rad/12,-side*(i%5?4:12),1)
 c.fillStyle='#ff8a45';c.fillRect(side*(w*.5-22),0,-side*20,2)
 }
 for(let pt of [[36,33],[105,28],[-5,53],[80,15]]){
 let [x,y,z]=proj(...pt);if(z<.1)continue
 c.save();c.translate(x,y);c.fillStyle='#ff8b47';c.fillRect(-3,-3,6,6);ring(7,'#ff8344');ring(10+(reduce?0:t/160%8),'#ff834474');c.restore()}
}
$('zoomIn').onclick=()=>{scale=Math.min(1.7,scale+.12);draw(performance.now())}
$('zoomOut').onclick=()=>{scale=Math.max(.65,scale-.12);draw(performance.now())}
$('rotate').onclick=()=>{spin=!spin;$('rotate').innerHTML=icon(spin?'pause':'play');$('rotate').title=spin?'Pause':'Play'}
earth.onpointerdown=e=>earth.setPointerCapture(e.pointerId)
earth.onpointermove=e=>{if(earth.hasPointerCapture(e.pointerId)){angle-=e.movementX*.45;draw(performance.now())}}
draw(0);if(!reduce)setInterval(()=>{if(!document.hidden&&view==='home'&&spin)draw(performance.now())},52)
window.addEventListener('resize',()=>draw(0))
