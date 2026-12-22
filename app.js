import {init,draw,preset} from './render.js'
const $=id=>document.getElementById(id),$$=q=>Array.from(document.querySelectorAll(q))
let s,last,chosen='red',ready=false,live=false,shown=0,stamp=performance.now(),history=[],delay=0,frames=0,rec=null,timer,resetting=false
const cn={red:'红',blue:'蓝',gold:'黄'},names=Object.keys(cn)
function progress(){
 if(s.grabs.length>1){
  let [a,b]=s.grabs
  return '重新定位  ·  偏移 '+Math.hypot(a[0]-b[0],a[1]-b[1]).toFixed(1)+' mm'
 }
 if(s.misses)return s.retry?'双指失去接触  ·  退回观察':'双指未夹住  ·  不重试'
 return s.disturb==='off'?'无外力扰动':'初次定位后推开罐子'
}
const policies={stale:'首帧冻结',coast:'匀速外推',live:'视觉追踪'}
const pct=y=>Math.max(0,Math.min(100,(y-150)/2.2))+'%'
function railUI(running){
 document.body.classList.toggle('tracking',s.track)
 document.body.classList.toggle('qwen',s.track&&s.planner==='Qwen')
 const [v,a]=$$('.telemetry span')
 notify('modeName',s.track?'抓空恢复':'视觉分拣')
 v.textContent=s.track?'托盘 Y':'腕高'
 a.textContent=s.track?'瞄准 Y':'指力'
 document.querySelector('.telemetry small').textContent=s.track?'−16 s   /   mm':'−12 s'
 $('radar').hidden=$('settings').hidden=!s.track
 $('partial').hidden=s.track
 $('text').placeholder=s.track?'试试「抓取蓝罐并放置」':'试试「按黄蓝红分拣」'
 $('recover').hidden=!s.track
 $('jointPanel').hidden=s.track
 $('taskHint').hidden=s.track||!s.cans
 if(!s.track){
  if(s.cans){
   $('text').placeholder='把画面最右边的罐子移到中央'
   notify('taskHint',(s.planner==='Qwen'?'模型':'本地')+'搬运 · 左后 / 后中 / 右后 · 左侧 / 中央 / 右侧 · 左前 / 前中 / 右前')
  }
  s.arm.q_rad.forEach((q,i)=>notify('actual'+i,(q*180/Math.PI).toFixed(1)+'°'))
  return
 }
 if(s.planner==='Qwen')$('text').placeholder='交给 Qwen，例如「拿画面最右边的罐」'
 notify('source',s.planner==='Qwen'?'QWEN  /  模型决策':'LOCAL  /  规则决策')
 notify('round',s.misses>1?'重试用尽':s.done.length?'放置成功':s.misses===1&&s.attempt===1?'首次抓空':s.attempt?'第 '+s.attempt+' 次抓取':'等待指令')
 notify('delta',progress())
 if(s.attempt&&!s.launched)notify('position',s.misses&&s.attempt===1?'未夹住 · 开度 '+s.last_gap+' mm':progress())
 const ended=!running&&!!(s.attempt>0||s.error||s.launched)
 
 if(s.launched){
  if(running&&Math.min(...s.force)>.1)notify('position','双指接触 · '+cn[chosen]+'罐')
  else if(!running&&s.goal!==null)notify('position','最终中心偏差 '+s.goal+' mm')
 }
 $('speed').value=String(s.velocity);$('retry').value=s.retry?'yes':'no'
 $('speed').disabled=$('retry').disabled=resetting||running
 for(let b of $$('#policy button'))b.classList.toggle('on',b.value===s.disturb)
 $('reverse').disabled=!running||!s.launched||s.paused||s.reversed||!['垂直抬升','追踪托盘'].includes(s.phase)
 $('reverse').hidden=$('reverse').disabled
 const o=s.estimate
 notify('turn',s.reversed?'轨道已换向':s.launched&&running?'运行中':s.launched?'本轮结束':'等待抓取')
 notify('pos',o&&o[3]<320?o[1].toFixed(1)+' mm':'定位中')
 notify('velocity',o&&o[3]<320?(o[2]>0?'+':'')+o[2].toFixed(1)+' mm/s':'')
 $('tip').hidden=!o||o[3]>=320
 if(o)$('tip').style.left=pct(o[1])
 $('aim').hidden=!s.aim
 if(s.aim)$('aim').style.left=pct(s.aim)
 notify('future',s.aim?'瞄准 '+s.aim.toFixed(1)+' mm':policies[s.policy])
 notify('count',s.done.length+' / 1')
 notify('autoBtn',ended?'重置本轮':(running?s.phase:'将'+cn[chosen]+'罐送上托盘'))
 $('autoBtn').disabled=running||resetting||s.paused||(!ended&&(!s.detected[chosen]||!o))
 for(let b of $$('#targets button'))b.disabled=running||resetting||(s.launched&&!running)
 if(!s.error && !s.paused){
  if(s.goal!==null&&!running)notify('msg','误差 '+s.goal+' mm · 稳定随行 '+s.travel+' mm')
  else if(s.phase==='检查落点')notify('msg','承重 '+s.support+' N · 连续合格 '+s.stable+' s')
  else if(s.active)notify('msg',s.launched?'托盘换向 · 视觉追踪':progress())
  else if(!s.launched)notify('msg',s.retry?'抓空后退回原位，重新观察并再试一次。':'抓空后停止，不再重试。')
 }
}
function tip(msg){$('toast').hidden=false;$('toast').textContent=msg;clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,3600)}
async function send(op,extra={}){
 if(!ready||!live)return tip('连接尚未就绪')
 if(resetting&&op!=='stop')return tip('正在更新场景，请稍候')
 if(['reset','stop'].includes(op))clearPlan()
 if(op==='reset'){resetting=true;refresh()}
 let t=performance.now()
 try{
  const r=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,...extra})})
  const a=await r.json();delay=Math.round(performance.now()-t)
  if(!a.ok)tip(a.error||'操作未生效')
  history.push({command:op,...extra,roundTripMs:delay,serverMs:a.ms,ok:a.ok,wall:Date.now()})
  return a.ok
 }catch{tip('请检查本机仿真连接')}
 finally{if(op==='reset'){resetting=false;refresh()}}
}
function choose(n){chosen=n;refresh()}
function notify(id,txt){if($(id).textContent!==txt)$(id).textContent=txt}
function refresh(){
 if(!s)return
 let running=s.active||s.batch.length>0
 if(running&&s.selected)chosen=s.selected
 $('task').value=s.track?'rail':s.cans?'cans':'cube'
 notify('live',!live?'已断开':s.paused?'已暂停':s.lock?'锁步仿真':'实时仿真')
 notify('lock',s.lock?'切换为实时':'切换为锁步')
 notify('pause',s.paused?'▷　继续':'Ⅱ　暂停')
 notify('count',s.done.length+' / '+(s.cans?3:1))
 for(let n of names){
  let button=document.querySelector('[data-name="'+n+'"]')
  button.classList.toggle('on',n===chosen)
  $('aim-'+n).classList.toggle('active',n===chosen)
  button.lastChild.textContent=cn[n]+(s.done.includes(n)?' ✓':s.cans?'罐':'色')
 }
 let pt=s.detected[chosen]?.xyz
 notify('position',pt?'X '+Math.round(pt[0])+'   Y '+Math.round(pt[1])+'   Z '+Math.round(pt[2])+'  mm':s.done.includes(chosen)?'本轮已完成':'顶面遮挡 · 可复位机械臂')
 notify('sense','RGB-D · '+s.vision+' Hz')
 notify('autoBtn',s.cans?'将'+cn[chosen]+'罐放入同色槽':'将'+cn[chosen]+'块放入标记区')
 $('all').hidden=!s.cans||s.track
 notify('all',running&&s.batch.length?'待分拣　'+s.batch.map(n=>cn[n]).join(' → '):'连续分拣全部')
 for(let b of $$('#auto button,#manual button,.actions [data-op]'))b.disabled=!!running||s.paused||!live||resetting
 $('runPlan').disabled=!!running||s.paused||!live||resetting||s.track||!s.cans
 for(let b of $$('#reset,#shuffle,#task'))b.disabled=resetting
 if(!pt||s.done.includes(chosen))for(let b of $$('#autoBtn,[data-op="pick"],[data-op="approach"]'))b.disabled=true
 $('all').disabled||=!Object.keys(s.detected).length
 $('all').disabled||=s.done.length>=3
 notify('phase',s.paused?'暂停 · '+s.phase:s.phase)
 notify('progress',s.total?s.index+' / '+s.total:'')
 $('track').firstChild.style.width=(s.total?100*s.index/s.total:0)+'%'
 notify('msg',resetting?'正在更新场景':s.error||((s.goal!==null&&!running&&s.phase.includes('放置'))?'落点误差 '+s.goal+' mm · 双指高位接触 '+s.ok+'/'+s.high+' 步':s.msg))
 railUI(!!running)
 notify('held',Math.min(...s.force)>.1?'双指接触':Math.max(...s.force)>.1?'单指接触':'未接触')
 for(let [i,k] of ['l','r'].entries()){$(k).value=s.force[i];notify(k+'f',s.force[i].toFixed(1)+' N')}
 notify('gap',s.gap.toFixed(1)+' mm');notify('peak',s.peak.toFixed(1)+' mm')
 notify('clock','SIM '+String(Math.floor(s.t/60)).padStart(2,'0')+':'+(s.t%60).toFixed(2).padStart(5,'0'))
 notify('rates','控制 '+s.hz+' Hz　物理 '+s.pace.toFixed(2)+'×　最近指令往返 '+delay+' ms')
 notify('tcp',s.xyz.map((x,i)=>'XYZ'[i]+' '+x.toFixed(1)).join('　')+' mm')
 if(last!==s.seq){
  let items=[]
  for(let log of [...s.log].reverse().slice(0,5)){
   let d=document.createElement('div'),c=document.createElement('code')
   c.textContent=log.t.toFixed(2);d.append(c,log.note);items.push(d)
  }
  $('events').replaceChildren(...items)
  for(let line of s.log)if(!last||line.id>last)history.push(line)
  last=s.seq
 }
}
$('preset').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{preset(i);$$('#preset button').forEach(x=>x.classList.toggle('on',x===b))})
for(let n of names){
 $('aim-'+n).onclick=document.querySelector('[data-name="'+n+'"]').onclick=()=>choose(n)
}
function tab(index){
 $$('#tabs button').forEach((b,i)=>b.classList.toggle('on',i===index))
 ;['planPanel','auto','manual'].forEach((id,i)=>$(id).hidden=i!==index)
}
$$('#tabs button').forEach((b,i)=>b.onclick=()=>tab(i))
let revision=0, command=''
function clearPlan(){
 revision++
 command=''
 $('steps').replaceChildren()
 $('runPlan').hidden=true
 notify('planInfo','预览时机械臂保持待命')
}
$('instruction').oninput=clearPlan
$('example').onclick=()=>{
 clearPlan()
 $('instruction').value='抓取红罐子放到桌边，把蓝罐放到黄罐上，再把黄罐放到红罐上'
}
$('preview').onclick=async()=>{
 const text=$('instruction').value.trim()
 if(!text)return tip('请输入任务')
 clearPlan()
 const ticket=revision
 $('preview').disabled=true
 notify('planInfo','正在等待模型拆解任务…')
 try{
  const r=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({op:'preview',task:text})})
  const result=await r.json()
  if(ticket!==revision)return
  if(!result.ok)throw Error(result.error||'解析失败')
  const blocked=result.steps.some(x=>x.reason)
  for(const step of result.steps){
   const item=document.createElement('li')
   item.textContent=step.color+'罐 → '+step.dest
   const detail=document.createElement('small')
   detail.textContent=step.reason||'执行前复核位置与占用'
   if(step.reason)detail.className='blocked'
   item.append(detail)
   $('steps').append(item)
  }
  history.push({command:'preview',text,result})
  const status=blocked?'整单暂停 · 存在未支持动作':s.track||!s.cans?'请切到饮料罐分拣后重新预览':'核对各步后可执行'
  notify('planInfo',result.ms+' ms · '+status)
  if(!blocked&&s.cans&&!s.track){
   command=result.steps.map(x=>'把'+x.color+'罐移到'+x.dest).join('；')
   $('runPlan').hidden=false
  }
 }catch(e){if(ticket===revision)notify('planInfo',e.message)}
 finally{$('preview').disabled=false}
}
$('runPlan').onclick=async()=>{
 if(!command||s.track||!s.cans)return
 const task=command
 clearPlan()
 const ok=await send('transfer',{task})
 notify('planInfo',ok?'已提交，进度见操作记录':'未能提交任务')
}
for(let b of $$('[data-op]'))b.onclick=()=>send(b.dataset.op,{color:chosen})
for(let op of ['pause','reset','stop','lock'])$(op).onclick=()=>send(op)
$('shuffle').onclick=()=>send('reset',{random:true})
$('task').onchange=e=>send('reset',{track:e.target.value==='rail',cans:e.target.value!=='cube'})
$('autoBtn').onclick=()=>s.track&&(s.launched||s.attempt||s.error)?send('reset'):send('auto',{color:chosen})
for(let b of $$('#policy button'))b.onclick=()=>send('reset',{disturb:b.value})
$('retry').onchange=e=>send('reset',{retry:e.target.value==='yes'})
$('speed').onchange=e=>send('reset',{speed:Number(e.target.value)})
$('reverse').onclick=()=>send('reverse')
$('all').onclick=()=>send('sort',{order:[chosen,...names.filter(n=>n!==chosen)]})
for(let id of ['open','close'])$(id).onclick=()=>send('grip',{open:id==='open'})
$('here').onclick=()=>$$('#coords input').forEach((b,i)=>b.value=s.xyz[i])
$('move').onclick=()=>send('move',{mm:$$('#coords input').map(b=>Number(b.value))})
for(let d of [1,-1])for(let i=0;i<3;i++){
 let b=document.createElement('button');b.textContent='XYZ'[i]+(d>0?' ＋':' －');b.onclick=()=>send('jog',{mm:[0,1,2].map(j=>j===i?d*parseInt($('step').value):0)});$('jog').append(b)
}
for(let i=0;i<6;i++){
 const label=document.createElement('label')
 label.innerHTML='J'+(i+1)+' <code id="actual'+i+'"></code><input type="number" step="0.1" aria-label="J'+(i+1)+' 目标角度">'
 $('axes').append(label)
}
$('readArm').onclick=()=>$$('#axes input').forEach((b,i)=>{
 b.value=(s.arm.q_rad[i]*180/Math.PI).toFixed(3)
})
$('sendArm').onclick=()=>{
 const target=$$('#axes input').map(b=>b.valueAsNumber*Math.PI/180)
 if(!target.every(Number.isFinite))return tip('请先读取角度并填写所有关节目标')
 send('joint',{q_rad:target})
}
$('phrase').onsubmit=e=>{
 e.preventDefault()
 let t=$('text').value.trim(),order=Array.from(new Set([...t].map(l=>({红:'red',蓝:'blue',黄:'gold'})[l]).filter(Boolean)))
 if(/停下|停止|取消/.test(t))send('stop')
 else if(/暂停|继续/.test(t)){if(s.paused===t.includes('继续'))send('pause')}
 else if(/^机械臂复位$|^复位$/.test(t))send('home')
 else if(/[，,；;]|然后|接着|再|罐子?上|桌边|堆叠/.test(t)){
  clearPlan()
  $('instruction').value=t
  tab(0)
  $('preview').click()
 }
 else if(!s.track&&s.cans&&!/^(按[红黄蓝]{3}分拣|全部分拣|分拣全部|放下|放入|(?:抓起|只抓|拿起|分拣)?[红黄蓝]色?罐?)$/.test(t)){
  send('transfer',{task:t})
  return
 }
 else if(s.track&&s.planner==='Qwen'&&t)send('auto',{task:t.slice(0,100)})
 else if(/全部|所有|全分/.test(t)||order.length===3)send('sort',{order:[...order,...names.filter(n=>!order.includes(n))]})
 else if(order.length===1){choose(order[0]);send(/只抓|拿起|抓起/.test(t)?'pick':'auto',{color:chosen})}
 else if(/放下|放入/.test(t))send('place')
 else return tip('可输入「抓起红罐」「按黄蓝红分拣」「放下」「停止」')
 $('text').value=''
}
window.onkeydown=e=>{if(e.key==='Escape')send('stop');if(e.target.tagName==='INPUT'||e.target.tagName==='SELECT')return
 if(e.code==='Space'){e.preventDefault();if(!e.repeat)send('pause')}
 if(['1','2','3'].includes(e.key))choose(names[Number(e.key)-1])
}
function download(blob,name){let link=document.createElement('a');link.download=name;link.href=URL.createObjectURL(blob);link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000)}
$('save').onclick=()=>download(new Blob([JSON.stringify(history,null,2)],{type:'application/json'}),'Orbit-log.json')
const film=document.createElement('canvas');film.width=1440;film.height=810
function composite(){
 let g=film.getContext('2d')
 g.fillStyle='#0e1319';g.fillRect(0,0,1440,810)
 function picture(id,x,y,w,h){let a=$(id),q=Math.max(w/a.width,h/a.height);g.save();g.beginPath();g.rect(x,y,w,h);g.clip();g.drawImage(a,x+(w-q*a.width)/2,y+(h-q*a.height)/2,q*a.width,q*a.height);g.restore()}
 function label(t,x,y,size,col='#ebeef0'){g.fillStyle=col;g.font='600 '+size+'px "Segoe UI","Microsoft YaHei"';g.fillText(t,x,y)}
 label('O R B I T     /     '+(s.track?'抓空恢复     ·     '+$('source').textContent:s.cans?'饮料罐分拣':'方块移放'),32,53,26)
 label('YAM   •   MUJOCO       '+$('clock').textContent,991,52,19,'#74ecc2')
 picture('view',30,83,948,632);picture('wrist',1000,83,410,307)
 label('腕部视角     /     夹爪反馈',1002,432,19,'#9bb0bf')
 label(s.phase,1000,495,32)
 label($('held').textContent+'    '+$('gap').textContent,1000,543,22,'#74ecc2')
 for(let i=0;i<2;i++){label(['L','R'][i]+'     '+s.force[i].toFixed(1)+' N',1000,596+i*45,19);g.fillStyle='#263641';g.fillRect(1120,583+i*45,278,12);g.fillStyle='#74ecc2';g.fillRect(1120,583+i*45,278*Math.min(s.force[i]/15,1),12)}
 if(s.track){
  label('观测 Y   '+$('pos').textContent+'     '+$('velocity').textContent,1000,698,20,'#74ecc2')
  label($('round').textContent+'     '+progress(),32,768,20,'#ffcd8b')
  label(s.launched?$('msg').textContent:'',555,768,19,'#b6c4cf')
  label(s.phase,765,53,24,'#74ecc2')
  return
 }
 label('已完成  '+$('count').textContent,1000,703,22)
 label('TCP     '+$('tcp').textContent,32,768,20,'#95a5b6');label($('msg').textContent,840,768,18,'#b6c4cf')
}
$('record').onclick=()=>{
 if(rec){rec.stop();rec=null;notify('record','⦿　录制');return}
 if(!ready||!s)return
 let chunks=[]
 composite();rec=new MediaRecorder(film.captureStream(30),{videoBitsPerSecond:5500000})
 rec.ondataavailable=e=>chunks.push(e.data)
 rec.onstop=()=>download(new Blob(chunks,{type:chunks[0].type}),'Orbit-'+Date.now()+'.webm')
 rec.start(1000);notify('record','■　保存录像')
}
let points=[],prev=-1
function plot(){
 if(s.t<prev)points=[]
 if(s.t===prev)return
 prev=s.t
 const duration=s.track?16:12
 if(s.track&&s.launched&&!s.active&&s.goal!==null)return
 points.push(s.track?[s.t,s.estimate&&s.estimate[3]<320?s.estimate[1]:null,s.aim]:[s.t,s.xyz[2],Math.min(...s.force)])
 while(points.length && points[0][0]<s.t-duration)points.shift()
 let g=$('plot').getContext('2d')
 g.clearRect(0,0,628,190)
 g.strokeStyle='#273139';g.lineWidth=2
 for(let y=2;y<190;y+=45){g.beginPath();g.moveTo(0,y);g.lineTo(628,y);g.stroke()}
 for(let k=1;k<3;k++){
  g.strokeStyle=k===1?'#74ecc2':'#ffa45d';g.lineWidth=3;g.beginPath()
  let pen=false,lastY
  for(let p of points){
   if(p[k]===null){pen=false;continue}
   const x=627-(s.t-p[0])*626/duration,y=182-(s.track?(p[k]-150)*.79:p[k]*(k===1?.7:12))
   if(!pen)g.moveTo(x,y)
   else if(s.track&&k===2)g.lineTo(x,lastY)
   g.lineTo(x,y);pen=true;lastY=y
  }
  g.stroke()
 }
 if(s.track){
  g.fillStyle='#8f9fae';g.font='19px Consolas'
  g.fillText('360',4,22);g.fillText('150',4,181)
 }
}
function frame(t){
 if(s&&ready&&shown!==s){
  shown=s;draw(s);plot()
  if(rec)composite()
  frames++
  if(t-stamp>1000){notify('ft',Math.round(frames*1000/(t-stamp))+' FPS');frames=0;stamp=t}
 }
 requestAnimationFrame(frame)
}
const feed=new EventSource('/events')
feed.onmessage=e=>{s=JSON.parse(e.data);live=true;refresh();if(ready)$('wait').hidden=true}
feed.onerror=()=>{live=false;notify('live','已断开');$('wait').hidden=false;notify('wait','本机连接中断，正在重连…')}
init().then(()=>{ready=true;if(s)$('wait').hidden=true;requestAnimationFrame(frame)}).catch(e=>{console.error(e);notify('wait','3D 初始化失败，请使用开启硬件加速的 Chrome 或 Edge。 '+e.message)})
