"""Moving tray task. Fixture drive and scoring alone read the rail joint.
Agent observations are timestamped RGB-D marker measurements in metres.
"""
from control import *
def marker(frame):
 hsv=cv2.cvtColor(frame.rgb,cv2.COLOR_RGB2HSV)
 v,u=np.nonzero(cv2.inRange(hsv,(140,120,55),(169,255,255)))
 if len(u)<115:return
 z=frame.depth[v,u]
 p=np.stack([(u+.5-320)*z/frame.K[0,0],(v+.5-240)*z/frame.K[1,1],z],axis=1)@frame.T[:3,:3].T+frame.T[:3,3]
 p=p[(np.abs(p[:,2]-.014)<.00065)&(abs(p[:,0]-.149)<.016)]
 if len(p)<115:return
 a,b=np.percentile(p[:,:2],[1,99],axis=0)
 if min(b-a)<.019 or b[1]-a[1]<.029:return
 return (float(frame.t),float((a[0]+b[0])/2+.052),float((a[1]+b[1])/2))
def observe(b):
 f=look(b,19)
 m=marker(f)
 if m is not None:return f,m,False
 g=look(b,97)
 return g,marker(g),True
def fit(samples,t):
 # Robust linear fit to recent raw marked-pixel positions. No speed input.
 if not samples:return None
 last=samples[-1][0]
 pts=[p for p in samples if last-p[0]<=.52]
 u,x,y=np.array(pts).T
 rate=0.
 if len(u)>=4 and np.ptp(u)>.24:
  a,b=np.triu_indices(len(pts),1)
  sel=(u[b]-u[a])>.16
  rate=float(np.clip(np.median((y[b]-y[a])[sel]/(u[b]-u[a])[sel]),-.026,.026))
 return [float(np.median(x)),float(np.median(y+(t-u)*rate)),rate,t-last]
class Pursuit(Station):
 def __init__(self):
  self.track=True
  self.policy='live'
  self.speed=.014
  self.flip=True
  self.turn_at=6.4
  super().__init__()
 def reset(self,randomize=False):
  self.samples=()
  self.launch=None
  self.turned=False
  self.anchor=None
  self.aim=None
  self.adjust=[]
  self.elapsed=0
  self.valid_samples=0
  self.backups=0
  self.coast=None
  self.score_force=0
  self.min_support=999.
  self.err_hi=0
  self.stop_rail=False
  self.reverse_at=None
  self.audit_rows=[]
  self.release_at=None
  self.path_mm=0.
  self.tray_start=None
  super().reset(randomize)
  if self.track:self.msg='选一罐，送上移动托盘'
 def see(self,obs):
  if obs and (not self.samples or self.samples[-1][0]<obs[0]):
   self.samples=(*self.samples[-25:],obs)
   if self.launch is not None and self.active:self.valid_samples+=1
 def submit(self,p):
  op=p['op']
  if op=='reset':
   self.track=bool(p.get('track',self.track))
   if self.track:p['cans']=True
   if p.get('policy') in ('live','coast','stale'):self.policy=p['policy']
   if 'speed' in p:self.speed=float(np.clip(int(p['speed']),9,18))*.001
   if 'flip' in p:self.flip=bool(p['flip'])
  if self.track:
   if op=='stop':self.stop_rail=True
   if op=='reverse':
    if not self.active or self.phase not in ('垂直抬升','追踪托盘') or self.turned:raise ValueError('仅在抬升或追踪阶段可提前换向')
    self.reverse_at=self.elapsed
    return
   if op in ('auto','place'):
    if self.active or self.paused:raise ValueError('请等待本轮完成或继续仿真')
    if self.launch is not None:raise ValueError('本轮已启动，请重置后再试')
    f=fit(self.samples,self.b.data.time)
    if not f or f[3]>.30:raise ValueError('尚未定位托盘，请稍后重试')
    super().submit(p)
    self.launch=self.b.data.time
    self.anchor=f[:2]
    self.log('启动轨道 · '+dict(live='视觉追踪',stale='首帧冻结',coast='匀速外推')[self.policy],initial_mm=np.round(np.array(self.anchor)*1000,2).tolist(),speed_mm=round(self.speed*1000),flip=self.flip)
    return
  super().submit(p)
 def drive(self):
  # Velocity servo on the rail's single slide DOF, never on a can.
  d=self.b.data
  j=d.joint('rail')
  self.elapsed=d.time-self.launch
  if not self.turned and ((self.flip and self.elapsed>=self.turn_at) or self.reverse_at is not None):
   self.turned=True
   self.log('轨道换向',elapsed=round(self.elapsed,3))
  vel=self.speed*(-.8 if self.turned else 1)
  if self.stop_rail or (vel>0 and j.qpos[0]>=.104) or (vel<0 and j.qpos[0]<=-.104):vel=0.
  d.qfrc_applied[self.b.model.joint('rail').dofadr[0]]=16.*(vel-j.qvel[0])
 def tick(self):
  if self.track and self.launch is not None:self.drive()
  return super().tick()
 def target_now(self):
  if self.policy=='stale':return [*self.anchor,0.,self.b.data.time-self.launch]
  if self.policy=='coast' and self.coast:
   x,y,v,t=self.coast
   return [x,y+(self.b.data.time-t)*v,v,self.b.data.time-t]
  obs=fit(self.samples,self.b.data.time)
  if not obs or obs[3]>.32:raise ValueError('视觉信号中断，已保留夹持，请重置')
  if self.policy=='coast':self.coast=[*obs[:3],self.b.data.time]
  return obs
 def intercept(self,z,duration,lead):
  x,y,v,age=self.target_now()
  hit=float(np.clip(y+v*lead,.157,.363))
  self.aim=[x,hit]
  cmd=dict(t=round(self.b.data.time,3),est_y_mm=round(y*1000,2),v_mm_s=round(v*1000,2),lead=lead,
           age_ms=round(age*1000,1),aim_y_mm=round(hit*1000,2))
  self.adjust.append(cmd)
  self.log('瞄准 Y '+str(round(hit*1000,1))+' mm',**{k:v for k,v in cmd.items() if k!='t'})
  return robot.Move(robot.pose([x,hit,z],rpy=[math.pi,0,math.pi]),ee='left',line=True,duration=duration)
 def delivery(self,push):
  push('追踪托盘',lambda:self.intercept(.136,2.10,2.17))
  push('校正落点',lambda:self.intercept(.076,1.03,1.08))
  push('最后对准',lambda:self.intercept(.039,.84,.96))
  push('松开夹爪',grip(.070))
  push('退出放置区',lambda:move(*self.aim,.14,.155))
  push('检查落点',1.55)
 def track_score(self,m,d,p,touched):
  tray=d.body('shuttle')
  support=0.
  for i,c in enumerate(d.contact):
   if set(m.geom_bodyid[c.geom])!={p.id,tray.id}:continue
   f=np.zeros(6);mujoco.mj_contactForce(m,d,i,f)
   support+=abs(float((c.frame.reshape(3,3).T@f[:3])[2]))
  err=float(np.linalg.norm(p.xpos[:2]-tray.xpos[:2]))
  self.score_force=round(support,3)
  ok=(not touched and support>.45 and err<.010 and abs(float(p.xpos[2])-.046)<.001 and float(p.xmat[8])>.995
      and np.linalg.norm(p.cvel[3:]-tray.cvel[3:])<.005)
  if ok:
   if not self.stable:self.tray_start=float(tray.xpos[1])
   self.path_mm=abs(float(tray.xpos[1])-self.tray_start)*1000
   self.min_support=min(self.min_support,support)
   self.err_hi=max(self.err_hi,err)
  if len(self.audit_rows)<1000:self.audit_rows.append([round(float(d.time),4),round(support,4),round(err*1000,3),bool(ok)])
  return ok
 def verdict(self):
  p=self.b.object_pose(self.target)[:3,3]
  xyz=self.b.object_pose('shuttle')[:3,3]
  self.goal=round(float(np.linalg.norm(p[:2]-xyz[:2]))*1000,2)
  ok=self.stable>=650 and self.goal<10 and max(self.force)<.05 and self.contact_steps==self.lift_steps and self.lift_steps>100
  self.phase=self.msg='放置成功' if ok else '放置未通过'
  self.done=[self.target] if ok else []
  self.stop_rail=True
  self.log(self.msg,policy=self.policy,stable_steps=self.stable,travel_mm=round(self.path_mm,2),
           min_support_N=round(self.min_support,3) if self.stable else None,peak_N=round(self.peak_load,2),penetration_mm=round(self.dip,3),
           err_mm=self.goal,held=self.contact_steps,high=self.lift_steps,final_mm=(p*1000).round(3).tolist(),
           tray_mm=(xyz*1000).round(3).tolist(),samples=self.valid_samples,backup_views=self.backups,plan=self.adjust)
 def state(self):
  z=super().state()
  z.update(track=self.track,policy=self.policy,flip=self.flip,velocity=round(self.speed*1000),reversed=self.turned)
  if self.track:
   o=fit(self.samples,self.b.data.time)
   z.update(shuttle=self.b.data.body('shuttle').xpos.tolist(),estimate=[round(i*1000,1) for i in o] if o else None,launched=self.launch is not None,
            anchor=round(self.anchor[1]*1000,1) if self.anchor else None,aim=round(self.aim[1]*1000,1) if self.aim else None,
            fixes=len(self.adjust),support=self.score_force,stable=round(self.stable*.002,3),travel=round(self.path_mm,2))
  return z
