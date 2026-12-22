import * as T from './three.js';
const $=id=>document.getElementById(id),pi=Math.PI,C=['#ed4939','#2867d7','#f4ad16'],names=['red','blue','gold'],v=(...args)=>new T.Vector3(...args)
const scene=new T.Scene(),root=new T.Group()
root.rotation.x=-pi/2; scene.add(root)
const grp=(par=root)=>{let g=new T.Group();par.add(g);return g}
const mat=(color,roughness=.51,metalness=.06,opts={})=>new T.MeshStandardMaterial({color,roughness,metalness,...opts})
function add(p,geo,m,x=0,y=0,z=0){
 let o=new T.Mesh(geo,m);o.position.set(x,y,z);p.add(o);o.castShadow=o.receiveShadow=true;return o
}
const box=(p,m,x,y,z,a,b,c)=>add(p,new T.BoxGeometry(a,b,c),m,x,y,z)
function cyl(p,m,x,y,z,r,h,rt=r){
 let a=add(p,new T.CylinderGeometry(rt,r,h,64),m,x,y,z);a.rotation.x=pi/2;return a
}
function ring(p,m,z,r,t,x=0,y=0){return add(p,new T.TorusGeometry(r,t,10,64),m,x,y,z)}
function texture(w,h,draw){
 let c=document.createElement('canvas');c.width=w;c.height=h;draw(c.getContext('2d'),w,h)
 let t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;return t
}
function plane(p,t,x,y,z,w,h,angle=0){
 let a=add(p,new T.PlaneGeometry(w,h),mat('white',.72,0,{map:t,transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1}),x,y,z)
 a.renderOrder=z>.0003?3:z>.0001?2:1;a.rotation.z=angle;a.castShadow=false;return a
}
const soft=texture(128,128,c=>{
 let gr=c.createRadialGradient(64,64,0,64,64,64);gr.addColorStop(0,'#101018ec');gr.addColorStop(.5,'#17152095');gr.addColorStop(1,'#1a152600');c.fillStyle=gr;c.fillRect(0,0,128,128)
})
function canvasLabel(t,n){
 let main=C[n]
 t.fillStyle=main;t.fillRect(0,0,1024,512)
 for(let i=0;i<2;i++){
  t.save();t.translate(i*512,0);t.fillStyle='#fffbec'
  t.beginPath();t.arc(255,315,88,0,2*pi);t.fill()
  t.fillStyle=main
  for(let j=-1;j<2;j++){
   t.beginPath();t.ellipse(256,315+j*26,93,9,-.39,0,2*pi);t.fill()
  }
  t.fillStyle='white';t.textAlign='center'
  t.font='900 109px Arial';t.fillText('ORBIT',257,154)
  t.font='bold 26px Arial';t.fillText(['B L O O D   O R A N G E','S E A   S A L T','Y U Z U   L I M E'][n],256,201)
  t.font='bold 20px Arial';t.fillText('SPARKLING    /    67 g',256,469)
  t.restore()
 }
}
const steel=mat(0xc7d0d7,.25,.82),coal=mat(0x1b2631,.34,.56),rubber=mat(0x151a23,.7,.12),ceramic=mat(0xe1e6e9,.29,.22),trim=mat(0x2d927e,.33,.48)
function can(id){
 const g=grp(),cap=mat(0x899199,.36,.74)
 let wrap=texture(1024,512,t=>canvasLabel(t,id))
 const label=mat('white',.31,.27,{map:wrap})
 g.userData.label=label
 let skin=cyl(g,label,0,0,-.001,.020,.055)
 skin.rotation.order='ZXY';skin.rotation.z=-.55
 cyl(g,steel,0,0,.0284,.020,.004,.0173)
 cyl(g,steel,0,0,-.0299,.0178,.0035,.020)
 ring(g,steel,-.0313,.0177,.0007)
 cyl(g,cap,0,0,.0306,.018,.0013)
 ring(g,steel,.0312,.0176,.0008); ring(g,steel,.03135,.015,.00028)
 cyl(g,steel,0,0,.0314,.00115,.0007)
 let tab=ring(g,steel,.03158,.004,.00062,-.0045,0);tab.scale.x=1.55
 let hole=cyl(g,coal,.007,0,.0313,.0048,.00012);hole.scale.x=1.3
 return g
}
const objs=C.map((col,i)=>{let a=can(i),b=grp();box(b,mat(col,.42,.15),0,0,0,.04,.04,.04)
 let shadow=plane(root,soft,0,0,.00035,.082,.082);return {a,b,shadow}})
const labels=objs.map(o=>o.a.userData.label.map)
let seed=97
function rnd(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296}
const wood=texture(2048,2048,(c,w,h)=>{
 c.fillStyle='#c19061';c.fillRect(0,0,w,h)
 for(let k=0;k<14;k++){
  c.fillStyle='rgba(255,225,178,'+(.04+rnd()*.14)+')';c.fillRect(0,k*150,w,149)
 }
 for(let j=0;j<17500;j++){
  let x=rnd()*w,y=rnd()*h,len=20+rnd()*880
  c.strokeStyle=(rnd()>.47?'rgba(85,43,12,':'rgba(255,242,198,')+(.014+rnd()*.068)+')'
  c.lineWidth=.4+rnd()*2;c.beginPath();c.moveTo(x,y)
  c.bezierCurveTo(x-len*.25,y+Math.sin(y/31)*7,x-len*.69,y+Math.sin(y/28)*8,x-len,y+2);c.stroke()
 }
})
let table=box(root,mat('white',.66,.035,{map:wood,bumpMap:wood,bumpScale:.00011}),.35,0,-.025,1.10,1.4,.05)
const pad=texture(1536,1024,(c,w,h)=>{
 c.fillStyle='#313f48';c.fillRect(0,0,w,h)
 c.fillStyle='#f2f7ff36'
 for(let x=0;x<w;x+=32)for(let y=0;y<h;y+=32)c.fillRect(x,y,2,2)
 c.strokeStyle='#edffff52';c.lineWidth=2;c.beginPath();c.roundRect(22,22,w-44,h-44,18);c.stroke()
 c.font='bold 25px Arial';c.fillStyle='#edffffa0';c.fillText('O R B I T      /      0 1',60,953)
 for(let i=0;i<88;i++){let x=384+i*12;c.fillRect(x,1000,2,i%5==0?-23:-11)}
 for(let i=0;i<6;i++){c.fillStyle=i<3?'#7ed9ba':'#d8f2e9';c.fillRect(1376+i*16,59,10,30)}
})
plane(root,pad,.301,.26,.00007,.528,.352,pi/2)
let rack=grp(),mono=grp(),edge=mat(0xc7ceca,.48,.25)
for(let k of [-1,1])box(rack,edge,.201+k*.043,.26,.006,.004,.313,.012)
for(let k of [-1.5,-.5,.5,1.5])box(rack,edge,.201,.26+k*.103,.006,.082,.004,.012)
for(let [i,y] of [.26,.363,.157].entries()){
 let t=texture(256,256,c=>{
 c.fillStyle='#19252e';c.fillRect(0,0,256,256);c.strokeStyle=C[i];c.lineWidth=8
 c.beginPath();c.arc(128,128,82,0,2*pi);c.stroke()
 c.fillStyle=C[i];c.font='bold 48px Arial';c.textAlign='center';c.fillText('0'+[2,3,1][i],128,145)
 })
 plane(rack,t,.201,y,.00018,.098,.082,pi/2)
 box(rack,mat(C[i]),.244,.26+(y-.26),.0122,.004,.042,.0003)
}
plane(mono,texture(128,128,c=>{c.fillStyle='#197561';c.fillRect(0,0,128,128);c.strokeStyle='#64ffbf';c.lineWidth=6;c.strokeRect(4,4,120,120)}),.225,.26,.00022,.097,.097)
box(root,mat(0x404954),0,0,-.8,6,6,.1)
for(let j=-5;j<6;j++){box(root,coal,.75*j,0,-.749,.003,6,.001);box(root,coal,0,.75*j,-.749,6,.003,.001)}
const rail=grp(),carriage=grp(rail)
const mint=mat(0x25efa8,.36,.25),beacon=mat(0xff28cb,.41,.13)
const brushed=mat(0x687780,.33,.63)
box(rail,rubber,.201,.26,.0015,.089,.321,.0028)
for(let k of [-1,1]){
 box(rail,brushed,.201+k*.033,.26,.0033,.006,.316,.0013)
 box(rail,steel,.201+k*.032,.26,.004,.002,.316,.00025)
 box(rail,coal,.201,.26+k*.155,.005,.089,.009,.01)
 for(let t of [-1,1])cyl(rail,brushed,.201+t*.036,.26+k*.155,.0103,.0025,.00065)
}
for(let i=0;i<31;i++)box(rail,brushed,.201,.110+i*.010,.0033,.050,.006,.001)
box(carriage,coal,0,0,0,.080,.072,.010)
box(carriage,beacon,-.052,0,.003,.024,.032,.004)
for(let i of [-1,1]){
 box(carriage,mint,i*.038,0,.0052,.003,.070,.0003)
 box(carriage,mint,0,i*.034,.0052,.075,.003,.0003)
}
ring(carriage,mint,.0051,.025,.0007)
for(let k of [0,1])box(carriage,mint,0,0,.0052,.012-k*.010,.002+k*.010,.00025)
const targets=[0xff8559,0x77ffcf].map(color=>{
 const m=new T.Mesh(new T.RingGeometry(.025,.0275,72),new T.MeshBasicMaterial({color,side:T.DoubleSide}))
 rail.add(m);return m
})
const planned=grp(rail)
for(let y of [-1,1]){
 let mark=box(planned,mat(0xffc257),0,y*.028,0,.073,.0015,.00025)
 mark.material.emissive.setHex(0x774500);mark.castShadow=false
}
let ruler=texture(1280,88,c=>{
 c.fillStyle='#18242b';c.fillRect(0,0,1280,88);c.fillStyle='#ccdce3'
 for(let i=0;i<65;i++)c.fillRect(i*20,0,3,i%5===0?33:15)
 c.font='bold 27px Arial';c.textAlign='center'
 for(let i=5;i<65;i+=5)c.fillText((i*5+100).toString(),i*20,68)
})
plane(rail,ruler,.263,.26,.00055,.32,.022,pi/2)
const main=new T.PerspectiveCamera(39,1.3,.006,8),wrist=new T.PerspectiveCamera(58,4/3,.007,5)
root.add(main,wrist);main.up.set(0,0,1)
let light=new T.DirectionalLight(0xffefdb,2.05);light.position.set(.78,1.32,-.09);light.target.position.set(.288,0,-.26)
scene.add(light,light.target)
light.castShadow=true
Object.assign(light.shadow.camera,{left:-.57,right:.57,top:.57,bottom:-.57,near:.1,far:3})
light.shadow.mapSize.set(2048,2048);light.shadow.bias=-.00015;light.shadow.normalBias=.00038;light.shadow.radius=3
scene.add(new T.HemisphereLight(0xe4efff,0xe5d7ca,1.42))
let rim=new T.DirectionalLight(0xc3ddff,.93);rim.position.set(-.5,.5,-1);scene.add(rim)
scene.background=new T.Color(0x35404d)
const robot=[]
function apply(o,p){
 o.matrixAutoUpdate=false
 o.matrix.set(p[3],p[4],p[5],p[0],p[6],p[7],p[8],p[1],p[9],p[10],p[11],p[2],0,0,0,1)
 o.matrixWorldNeedsUpdate=true
}
let renderer
let theta=-.54,elev=.71,dist=.655,drag
const center=v(.279,.257,.106)
const canvas=$('view'),small=$('wrist')
function view(){
 let l=dist*Math.cos(elev)
 main.position.set(center.x+l*Math.cos(theta),center.y+l*Math.sin(theta),center.z+dist*Math.sin(elev))
 main.quaternion.setFromRotationMatrix(new T.Matrix4().lookAt(main.position,center,main.up))
}
export function preset(i){[theta,elev,dist]=[[ -.54,.71,.655],[.79,.67,.598],[0,1.56,.594],[-.85,.56,.878]][i];view()}
canvas.onwheel=e=>{e.preventDefault();dist=Math.min(1.05,Math.max(.36,dist*Math.exp(e.deltaY*.001)));view()}
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,theta,elev];canvas.setPointerCapture(e.pointerId)}
canvas.onpointermove=e=>{if(drag){theta=drag[2]-(e.clientX-drag[0])*.007;elev=Math.max(.2,Math.min(1.56,drag[3]+(e.clientY-drag[1])*.006));view()}}
canvas.onpointerup=canvas.onpointercancel=()=>drag=null
canvas.ondblclick=()=>preset(0)
export async function init(){
 renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'})
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap
 renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.0
 let env=texture(1024,512,c=>{
  c.fillStyle='#4b5869';c.fillRect(0,0,1024,512)
  c.fillStyle='#dbe7f3';c.fillRect(0,0,1024,117);c.fillStyle='#161c26';c.fillRect(0,260,1024,252)
  for(let x of [62,164,315,664,910]){c.fillStyle='#ffffff';c.fillRect(x,121,38,132)}
 })
 env.mapping=T.EquirectangularReflectionMapping;scene.environment=env
 let a=await (await fetch('/mesh')).arrayBuffer(),n=new DataView(a).getUint32(0,true),off=4+Math.ceil(n/4)*4
 let ar=JSON.parse(new TextDecoder().decode(new Uint8Array(a,4,n)))
 for(let [i,k,nv,nf] of ar){
  let geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.BufferAttribute(new Float32Array(a,off,nv*3),3));off+=nv*12
  geo.setIndex(new T.BufferAttribute(new Uint32Array(a,off,nf*3),1));off+=nf*12
  geo.computeVertexNormals()
  robot.push(add(root,geo,[coal,ceramic,coal,ceramic,trim,ceramic,coal,rubber,rubber,steel][k]))
 }
 view()
}
export function draw(s){
 s.mesh.forEach((p,i)=>apply(robot[i],p));apply(wrist,s.wrist)
 rack.visible=s.cans&&!s.track;mono.visible=!s.cans;rail.visible=s.track
 if(s.track){
  targets.forEach((m,i)=>{
   m.visible=!!s.grabs[i]&&!s.launched
   if(m.visible)m.position.set(s.grabs[i][0]/1000,s.grabs[i][1]/1000,.0009)
  })
  carriage.position.set(...s.shuttle)
  planned.visible=!!s.aim&&s.active&&s.index<10
  if(planned.visible)planned.position.set(.201,s.aim/1000,.0153)
 }
 s.bodies.forEach((p,i)=>{
  let {a,b,shadow}=objs[i];a.visible=s.cans;b.visible=!s.cans
  a.userData.label.map=labels[(s.twins==='left'&&i===2)||(s.twins==='right'&&i===1)?0:i]
  apply(s.cans?a:b,p)
  let onTray=s.track&&Math.abs(p[0]-.201)<.03&&Math.abs(p[1]-s.shuttle[1])<.03
  shadow.position.set(p[0],p[1],onTray?.0144:.00038);shadow.material.opacity=Math.max(0,1-20*(p[2]-(s.cans?.032:.02)))
 })
 let w=Math.min(1440,Math.round(canvas.clientWidth*1.45)),h=Math.round(w*canvas.clientHeight/canvas.clientWidth)
 if(w<50||!h)return
 if(canvas.width!=w||canvas.height!=h){canvas.width=w;canvas.height=h;main.aspect=w/h;main.updateProjectionMatrix();renderer.setSize(w,h,false)}
 renderer.setScissorTest(false)
 renderer.setViewport(0,0,w,h);renderer.render(scene,main)
 canvas.getContext('2d').drawImage(renderer.domElement,0,0)
 let u=Math.min(560,w,Math.floor(h*4/3)),l=Math.floor(.75*u)
 renderer.setScissorTest(true);renderer.setViewport(0,0,u,l);renderer.setScissor(0,0,u,l)
 renderer.render(scene,wrist)
 small.getContext('2d').drawImage(renderer.domElement,0,h-l,u,l,0,0,small.width,small.height)
 for(let id of ['can-1','can-2','can-3']){
  const badge=$(id),pos=s.poses.find(row=>row.key===id)?.xyz
  badge.hidden=!s.twins||!pos
  if(!badge.hidden){
   const q=v(pos[0]/1000,pos[2]/1000,-pos[1]/1000).project(main)
   badge.style.left=(50+50*q.x)+'%';badge.style.top=(50-50*q.y)+'%'
  }
 }
 for(let n of names){
  let o=$('aim-'+n),p=s.detected[n]?.xyz
  o.hidden=!p||s.active||s.done.includes(n)||(s.track&&s.launched)
  if(!o.hidden){
   let q=v(p[0]/1000,p[2]/1000,-p[1]/1000).project(main)
   o.style.left=(50+50*q.x)+'%';o.style.top=(50-50*q.y)+'%'
  }
 }
}
