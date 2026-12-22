from vision import *
import collections
from robotd.robots.yam_station.scene import READY_Q, ARM_JOINTS
from time import perf_counter as now
CN={'red':'红','gold':'黄','blue':'蓝'}
def new_layout(seed=None):
 rng=np.random.default_rng(seed)
 points=np.array([[.38,.26],[.324,.354],[.324,.166]])+rng.uniform(-.009,.009,(3,2))
 rng.shuffle(points)
 return [tuple(row) for row in points]
class EmptyGrasp(ValueError):pass
class Station:
 def __init__(self):
  self.angle=215
  self.cans=True
  self.bin=DROP
  self.done=[]
  self.layout=None
  self.b=None
  self.events=[]
  self.n=0
  self.paused=False
  self.lockstep=False
  self.frames=0
  self.rate=0
  self.fps=0
  self.reset()
 def reset(self,randomize=False):
  if self.b:
   self.c.stop()
   self.b.close()
  if randomize:self.layout=new_layout()
  self.b,self.c=build(self.layout,self.cans,getattr(self,'track',False))
  self.done=[]
  self.cmd=None
  self.queue=[]
  self.paused=False
  self.phase='待命'
  self.mode='idle'
  self.detected={}
  self.sight=0
  self.idx=0
  self.total=0
  self.target=''
  self.saved=None
  self.peak=0
  self.contact_steps=self.lift_steps=0
  self.force=[0,0]
  self.dip=0.
  self.peak_load=0.
  self.stable=0
  self.error=''
  self.msg='请选择物体'
  self.goal=None
  self.tickcount =0
  self.active=False
  self.pads={}
  self.ids={}
  m=self.b.model
  self.table=m.geom("table").id
  for i in range(m.ngeom):
   n=m.geom(i).name
   if n.startswith('left_tip_') and 'pad' in n:self.pads[i]=int('right' in n)
   if m.body(m.geom_bodyid[i]).name in colors:self.ids[i]=m.body(m.geom_bodyid[i]).name
  audit_cube.record=self.audit
  for _ in range(12):self.c.tick()
  self.log('场景已重置' if not randomize else '物体位置已随机调整')
 def log(self,note,**info):
  self.n+=1
  e=dict(id=self.n,t=round(self.b.data.time,3),wall=round(now(),5),note=note,**info)
  self.events=(self.events+[e])[-80:]
  print(json.dumps(e,ensure_ascii=False),flush=True)
 def audit(self,m,d):
  # force and post hoc scoring only, no target positions enter the motion plan
  pair=[0.,0.]
  measured=[0.,0.]
  touched=False
  supported=False
  for i,contact in enumerate(d.contact):
   a,b=map(int,contact.geom)
   if b in self.pads:a,b=b,a
   if self.target and self.active and (self.ids.get(a)==self.target or self.ids.get(b)==self.target):
    self.dip=max(self.dip,-float(contact.dist)*1000)
    other=b if self.ids.get(a)==self.target else a
    if other==self.table:supported=True
    if m.body(m.geom_bodyid[other]).name.startswith('left_'):touched=True
   if a not in self.pads or b not in self.ids:continue
   f=np.zeros(6)
   mujoco.mj_contactForce(m,d,i,f)
   measured[self.pads[a]]+=float(f[0])
   if self.ids[b]==self.target:pair[self.pads[a]]+=float(f[0])
  self.force=measured
  self.pair=pair
  if self.target and self.mode in ('pick','auto','place'):
   self.peak_load=max(self.peak_load,max(pair))
   z=float(d.body(self.target).xpos[2])
   self.peak=max(self.peak,z)
   if self.phase=='检查落点':
    p=d.body(self.target)
    ok=supported and not touched and abs(z-(.032 if self.cans else .02))<.001 and p.xmat[8]>.995 and np.linalg.norm(p.xpos[:2]-self.bin)<.01 and np.linalg.norm(p.cvel[3:])<.005
    if getattr(self,'track',False):ok=self.track_score(m,d,p,touched)
    self.stable=self.stable+1 if ok else 0
   if z>.08:
    self.lift_steps+=1
    self.contact_steps+=int(min(pair)>.01)
 def camera(self):
  f,w,det=self.b._on_render_thread(both,self.b,self.angle,self.cans)
  self.detected=det
  self.sight=now()
  return np.hstack([f.rgb,w['rgb']]),det
 def state(self):
  s=robot.State(self.c.state())
  return dict(cans=self.cans,done=self.done,t=round(self.b.data.time,3),paused=self.paused,lock=self.lockstep,
   xyz=(s.ee['left'].T[:3,3]*1000).round(2).tolist(),gap=round(s.grippers['left']['width']*1000,2),
   force=[round(i,2) for i in self.force],active=self.active,mode=self.mode,phase=self.phase,index=self.idx,total=self.total,
   msg=self.msg,error=self.error,goal=self.goal,peak=round(self.peak*1000,1),selected=self.target,angle=self.angle,
   ok=self.contact_steps,high=self.lift_steps,log=self.events[-6:],hz=self.rate,fps=self.fps,seq=self.n)
 def halt(self,reason='动作已取消'):
  self.c.stop()
  self.queue=[]
  self.cmd=None
  self.active=False
  self.mode='idle'
  self.phase='已停止'
  self.msg=reason
  self.log(reason)
 def fault(self,e):
  self.halt('动作中止')
  self.error=str(e)[:150]
  self.phase='未完成'
  self.log(self.error)
 def submit(self,p):
  op=p['op']
  self.error=''
  if op=='reset':
   self.cans=p.get("cans",self.cans)
   self.reset(p.get('random',False));return
  if op=='pause':
   self.paused=not self.paused
   self.log('暂停物理时钟' if self.paused else '继续仿真');return
  if op=='stop':
   self.halt();return
  if op=='angle':
   self.angle={215:155,155:180,180:215}[self.angle]
   self.sight=0
   self.log('切换主相机');return
  if op=='lock':
   self.lockstep=not self.lockstep
   self.log('锁步 · 空闲时冻结' if self.lockstep else '实时 · 连续推进');return
  if self.active:raise ValueError('请先停止当前动作')
  if self.paused:raise ValueError('请先继续仿真')
  s=robot.State(self.c.state())
  xyz=s.ee['left'].T[:3,3].copy()
  actions=[]
  def push(label,cmd):actions.append((label,cmd))
  def goto(label,a,z,v=.16):push(label,move(*a,z,v))
  if op in ('pick','auto','approach'):
   name=p.get('color','red')
   if min(self.force)>.1:raise ValueError('夹爪中有物体，请先放下')
   if name not in self.detected or now()-self.sight>.55:raise ValueError('看不清目标顶面，请切换视角或回到初始姿态')
   pt=np.array(self.detected[name]['xyz'])/1000
   if self.cans and name in self.done:raise ValueError("已分拣该罐，请选择其他颜色")
   if not (.17<pt[0]<.42 and .115<pt[1]<.405):raise ValueError('目标超出工作区')
   self.bin=BINS[name] if self.cans else DROP
   if op=='auto' and not getattr(self,'track',False) and any(np.linalg.norm(np.array(q['xyz'][:2])/1000-self.bin)<.065 for q in self.detected.values()):raise ValueError('放置区已被占用，请重置场景')
   self.target=name
   self.saved=pt.copy()
   self.goal=None
   self.lift_steps=self.contact_steps=0
   self.peak=0
   self.dip=self.peak_load=self.stable=0
   self.log('RGB-D 定位 · '+CN[name]+('罐' if self.cans else '色物体'),xyz=self.detected[name]['xyz'],age_ms=round((now()-self.sight)*1000,1))
   if xyz[2]<.085:goto('抬高手臂',xyz[:2],.12)
   push('张开夹爪',grip(.070))
   goto('移动至上方',pt[:2],.105,None)
   if op!='approach':
    goto('下降对准',pt[:2],pt[2]-(.043 if self.cans else .029),.115)
    push('闭合夹爪',grip(0))
    goto('垂直抬升',pt[:2],.136,.135)
  if op in ('place','auto'):
   if op=='place':
    if self.target not in colors or min(self.force)<.05:raise ValueError('未检测到双指夹持')
    if xyz[2]<.10:goto('垂直抬升',xyz[:2],.136,.135)
   if getattr(self,'track',False):self.delivery(push)
   else:
    goto('移至放置区',self.bin,.136,.18)
    goto('平稳下放',self.bin,.026 if self.cans else .016,.135)
    push('松开夹爪',grip(.070))
    goto('退出放置区',self.bin,.14,.155)
    push('检查落点',.65)
  if op=='home':
   if min(self.force)>.1:raise ValueError('先放下物体，再复位机械臂')
   if xyz[2]<.09:goto('抬高手臂',xyz[:2],.12)
   push('回到初始姿态',robot.Move(READY_Q['left'],joints=list(ARM_JOINTS['left'])))
  if op=='grip':push('张开夹爪' if p['open'] else '闭合夹爪',grip(.070 if p['open'] else 0))
  if op in ('jog','move'):
   a=np.asarray(p['mm'],float)/1000
   if a.shape!=(3,) or not np.all(np.isfinite(a)):raise ValueError('坐标无效')
   if op=='jog':a=xyz+a
   if np.any(a<[.135,.075,.008]) or np.any(a>[.46,.45,.29]):raise ValueError('超出工作区，请调整坐标')
   if op=='jog' or np.linalg.norm(xyz-a)<.0002:
    T=s.ee['left'].T.copy()
    T[:3,3]=a
    push('末端微调',robot.Move(T,ee='left',line=True,speed=.085))
   else:goto('末端移动',a[:2],a[2],.13 if s.ee['left'].T[2,2]<-.99 else None)
  if not actions:raise ValueError('未知操作')
  self.mode=op
  self.msg='正在执行'
  self.idx=0
  self.total=len(actions)
  self.queue=actions
  self.active=True
  self.next()
 def next(self):
  if not self.queue:
   mode=self.mode
   self.active=False
   self.cmd=None
   self.phase='完成'
   self.msg='动作完成'
   if mode in ('place','auto'):
    if getattr(self,'track',False):return self.verdict()
    pos=self.b.object_pose(self.target)[:3,3]
    self.goal=round(float(np.linalg.norm(pos[:2]-self.bin)*1000),2)
    passed=(self.stable>=250 and self.goal<10 and abs(pos[2]-(.032 if self.cans else .02))<.001 and max(self.force)<.05 and self.lift_steps>100 and self.contact_steps==self.lift_steps)
    if passed and self.target not in self.done:self.done.append(self.target)
    self.msg='放置成功' if passed else '放置未通过'
    self.phase=self.msg
    self.log(self.msg,stable_steps=self.stable,peak_N=round(self.peak_load,2),penetration_mm=round(self.dip,4),err_mm=self.goal,peak_mm=round(self.peak*1000,2),held=self.contact_steps,high=self.lift_steps,final_mm=(pos*1000).round(3).tolist())
   elif mode=='pick':
    self.msg='已夹持 · 等待放置' if min(self.force)>.05 else '未夹稳'
    self.log(self.msg)
   else:self.log(self.msg)
   return
  self.phase,spec=self.queue.pop(0)
  self.idx+=1
  self.cmd=None
  try:
   if callable(spec):spec=spec()
   self.cmd=self.c.submit(spec) if type(spec)!=float else self.b.data.time+spec
  except Exception:
   self.active=False
   self.queue=[]
   self.phase='指令被拒绝'
   self.msg='无法到达，请调整坐标'
   raise
  self.log(self.phase,step=self.idx)
 def tick(self):
  if self.paused or (self.lockstep and not self.active):return False
  self.c.tick()
  self.tickcount+=1
  if self.active:
   if type(self.cmd)==float:
    if self.b.data.time>=self.cmd:self.next()
   elif self.cmd.finished:
    if self.cmd.status!='done':raise ValueError('运动未完成 · '+str((self.cmd.result or {}).get('reason',self.cmd.status)))
    if self.phase=='闭合夹爪' and self.mode in ('auto','pick') and min(self.force)<.05:raise EmptyGrasp('抓空，请调整视角后重试')
    if self.phase=='垂直抬升' and min(self.force)<.05:raise ValueError('抬升中失去接触')
    self.next()
  return True

