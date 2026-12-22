"""Bounded recovery for an actual empty close. No simulator reset or object pose writes."""
from track import *
import planner, instance_lab, os

class Recovery(Pursuit):
 tap_force_n=.86  # Magnitude of each simulated pulse, in newtons.
 def __init__(self,model=False):
  self.model=model
  self.disturb='once'
  self.retry=True
  self.trace=None
  super().__init__()
  self.turn_at=1.
 def reset(self,randomize=False):
  self.stage=''
  self.attempt=0
  self.failed=0
  self.goal_text=''
  self.waiting=None
  self.snapshot=None
  self.points=[]
  self.history_start=0
  self.last_gap=None
  super().reset(randomize)
  if self.track:
   self.b.data.joint('rail').qpos[0]=-.008
   mujoco.mj_forward(self.b.model,self.b.data)
 def cancel(self):
  if self.waiting:self.waiting.cancel()
  self.waiting=None
  if self.stage and self.target:self.b.data.body(self.target).xfrc_applied[:]=0
  self.stage=''
 def halt(self,reason='动作已取消'):
  self.cancel()
  self.stop_rail=True
  super().halt(reason)
 def submit(self,p):
  op=p['op']
  if op=='reset':
   self.cancel()
   if p.get('disturb') in ('off','once','twice'):self.disturb=p['disturb']
   self.retry=bool(p.get('retry',self.retry))
   p['policy']='live'
  if self.track and op in ('pick','place','approach'):raise ValueError('请使用整轮抓放')
  if self.track and op=='auto':
   if self.active or self.stage or self.paused or self.attempt:raise ValueError('请先重置本轮')
   name=p.get('color','red')
   if name not in colors:raise ValueError('未知目标')
   task=p.get('task','')
   if task and not self.model:raise ValueError('自然语言需要启用本机模型')
   self.goal_text=str(task)[:100] or '取'+CN[name]+'罐送到移动托盘'
   self.explicit='' if task else name
   self.target=name
   self.history_start=self.n
   self.decide(False)
   return
  if self.stage and op not in ('pause','stop','reset'):raise ValueError('正在执行抓取流程')
  return super().submit(p)
 def decide(self,again):
  self.active=False
  self.cmd=None
  self.stage='observe'
  self.phase='重新观察' if again else '选择目标'
  self.msg=self.phase
  self.retrying=again
  self.wait_from=now()
  self.observed_after=self.b.data.time if again else -1
  self.log(self.phase)
 def choose(self):
  snap=self.snapshot
  if not snap or snap[0].t<self.observed_after or now()-snap[2]>.4:
   if now()-self.wait_from>3:raise ValueError('未获得新画面')
   return
  f,det,_=snap
  jpg=cv2.imencode('.jpg',f.rgb[:,:,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])[1].tobytes()
  if self.trace:(self.trace/('retry.jpg' if self.retrying else 'start.jpg')).write_bytes(jpg)
  self.frame_time=f.t
  if self.model:
   self.wait_from=now()
   self.numbered = not self.retrying and os.getenv('ORBIT_INSTANCE') == '1'
   if self.numbered:
    image = cv2.cvtColor(f.rgb, cv2.COLOR_RGB2BGR)
    boxes = instance_lab.propose(image)
    view = instance_lab.annotate(image, boxes)
    self.proposals = boxes, det
    if self.trace:cv2.imwrite(str(self.trace/'numbered.jpg'), view)
    self.waiting = planner.POOL.submit(instance_lab.select, view, len(boxes), self.goal_text, 8000)
   else:
    self.waiting=planner.POOL.submit(planner.choose,jpg,self.goal_text,self.target if self.retrying else '')
   self.stage='infer'
   self.phase='Qwen 判断中'
   self.log(self.phase)
  else:
   self.act('retry' if self.retrying and self.target in det else 'stop' if self.retrying else self.target)
 def act(self,action):
  self.log('决策 · '+action,source='vLLM' if self.model else 'local',ms=round((now()-self.wait_from)*1000),image_t=round(self.frame_time,3))
  if action=='stop':raise ValueError('本轮放弃 · 未确认目标')
  if self.retrying:
   if action!='retry' or self.attempt!=1:raise ValueError('无效重试')
  elif action not in colors or (self.explicit and self.explicit!=action):raise ValueError('目标不符')
  else:self.target=action
  # Always re-check a current RGB-D detection after any model latency.
  snap=self.snapshot
  if not snap or now()-snap[2]>.35 or self.target not in snap[1]:raise ValueError('当前画面无法再次确认目标')
  self.detected=snap[1];self.sight=snap[2]
  self.attempt+=1
  self.stage='take'
  self.began=self.b.data.time
  self.points.append(self.detected[self.target]['xyz'])
  self.sign=-1 if self.points[-1][0]>352 else 1
  self.log('第 '+str(self.attempt)+' 次抓取',xy_mm=self.points[-1][:2])
  super().submit({'op':'pick','color':self.target})
 def empty(self):
  self.failed+=1
  self.last_gap=self.state()['gap']
  self.log('抓空 · 双指未夹住',gap_mm=self.last_gap,force_N=[round(x,3) for x in self.force])
  self.queue=[]
  self.cmd=None
  self.active=False
  if self.failed>=2 or not self.retry:raise ValueError('抓空 · 已停止重试')
  self.stage='retreat'
  super().submit({'op':'grip','open':True})
  self.phase='抓空 · 张开夹爪'
 def tick(self):
  if self.paused:return False
  if self.stage=='observe':self.choose()
  elif self.stage=='infer':
   if now()-self.wait_from>planner.LIMIT:raise ValueError('模型超时，已停止')
   if self.waiting.done():
    try:answer=self.waiting.result()
    except Exception as ex:raise ValueError('模型未返回有效选项 · '+type(ex).__name__) from ex
    self.waiting=None
    if self.numbered:
     key = instance_lab.resolve_instance(answer, *self.proposals)
     self.log('实例选择',number=answer,track=key,boxes=self.proposals[0])
     if key != 'stop':
      current = self.snapshot
      if not current or current[0].t < self.frame_time or key not in current[1]:
       raise ValueError('实例已不可见')
      delta = np.subtract(current[1][key]['uv'], self.proposals[1][key]['uv'])
      if np.linalg.norm(delta) > 12:raise ValueError('目标移动，请重新观察')
     answer = key
    self.act(answer)
  if self.stage=='take':
   # Simulated external tap at the base. Apply force and torque only, never edit pose/velocity.
   k=round((self.b.data.time-self.began)/.004)-75
   tapped=self.disturb=='twice' or (self.disturb=='once' and self.attempt==1)
   a=self.tap_force_n*self.sign if tapped and 0<=k<320 and k%80<23 else 0
   body=self.b.data.body(self.target)
   body.xfrc_applied[0]=a
   body.xfrc_applied[4]=-.031*a
  try:
   ran=super().tick()
  except EmptyGrasp:
   if self.stage!='take':raise
   self.empty()
   return True
  if not self.active:
   if self.stage=='retreat':
    self.stage='home'
    super().submit({'op':'home'})
   elif self.stage=='home':self.decide(True)
   elif self.stage=='take':
    self.stage=''
    super().submit({'op':'place'})
  return ran
 def state(self):
  z=super().state()
  z.update(active=bool(self.stage or self.active),attempt=self.attempt,misses=self.failed,retry=self.retry,
           disturb=self.disturb,planner='Qwen' if self.model else 'local',grabs=self.points,last_gap=self.last_gap)
  return z
