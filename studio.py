from recover import *
from joint_control import joint_state, start_joint_move
from task_run import Task, twin_scene, new_layout
from can_pose import observe_cans, associate
from instance_monitor import monitor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import queue,traceback,struct,webbrowser
from threading import Thread, Event, Condition
from urllib.parse import urlsplit

# Export the compiled simulation's visual meshes. Only a renderer consumes these transforms.
def assets(m):
 items=[];data=bytearray()
 for i in range(m.ngeom):
  k=m.geom_dataid[i]
  if not 0<=k<=9 or not m.body(m.geom_bodyid[i]).name.startswith('left_'):continue
  a=m.mesh_vertadr[k];j=m.mesh_faceadr[k]
  v=m.mesh_vert[a:a+m.mesh_vertnum[k]]
  f=m.mesh_face[j:j+m.mesh_facenum[k]]
  items.append([int(i),int(k),len(v),len(f)])
  data.extend(v.astype('<f4').tobytes());data.extend(f.astype('<u4').tobytes())
 h=json.dumps(items).encode()
 return [row[0] for row in items],struct.pack('<I',len(h))+h+b' '*(-len(h)%4)+data
def pose(v,R):return np.r_[v,R].round(7).tolist()
def render_state(s):
 d=s.b.data
 names=list(colors)
 z=s.state()
 s.tcp_xy=z['xyz'][:2]
 z.update(twins=s.twins,poses=s.pose_rows,seed=s.seed,layout_m=s.layout)
 if not s.track:z['arm']=joint_state(s)
 if task is not None:z['active']=True
 z.update(mesh=[pose(d.geom_xpos[i],d.geom_xmat[i]) for i in indices],
          bodies=[pose(d.body(n).xpos,d.body(n).xmat) for n in names],
          wrist=pose(d.cam('left_wrist').xpos,d.cam('left_wrist').xmat),
          detected={} if s.twins else s.detected,vision=s.vision,pace=s.pace,batch=s.batch)
 return z
def sense(b,angle,cans,track):
 f=look(b,angle)
 return f,detect(f,cans),observe(b)[1:] if track else (None,False)
def eyes():
 global seen
 while True:
  if now()-last_view>2 and not (s.active or s.stage):
   time.sleep(.12);continue
  with render_lock:
   b=s.b
   stamp=now()
   f,det,(obs,backup)=b._on_render_thread(sense,b,s.angle,s.cans,s.track)
   if b is s.b:
    if backup and s.active:s.backups+=1
    s.see(obs)
    if s.twins:
     objects=observe_cans(f)
     if not s.anchors and task is None:
      try:s.anchors=associate(objects)
      except ValueError:pass
     monitor(s,objects,task,s.tcp_xy)
    else:s.detected=det
    s.sight=stamp
    s.snapshot=(f,det,stamp)
    seen+=1
  time.sleep(max(.002,.05-(now()-stamp)))
def control():
 global packet,serial,task
 due=last=lastsend=now()
 frames=steps=0
 earlier=seen
 pending=0
 while True:
  if now()-last_view>3 and task is None and not (s.active or s.stage) and commands.empty():
   time.sleep(.08);due=last=now();frames=steps=0;earlier=seen;continue
  try:
   p,reply,t=commands.get_nowait()
  except queue.Empty:p=None
  if p:
   try:
    op=p['op']
    if op in ('reset','stop'):
     if task is not None:task.cancel();task=None
     s.batch=[];s.misses=0
    if task is not None and op!='pause':
     raise ValueError('搬运任务进行中，请先停止')
    if s.batch and op in ('transfer','joint'):raise ValueError('请先停止分拣')
    if op=='reset':
     twins=p.get('twins',s.twins)
     if twins not in ('','left','right'):raise ValueError('未知实例布局')
     if twins and (p.get('track',s.track) or not p.get('cans',s.cans)):raise ValueError('请选择静态罐场景')
     with render_lock:
      if twins and p.get('random'):
       seed=p.get('seed',int(np.random.default_rng().integers(2**31)))
       if type(seed)!=int or not 0<=seed<2**32:raise ValueError('布局种子无效')
       s.layout=new_layout(seed)
       s.seed=seed
       p['random']=False
      elif 'twins' in p or twins!=s.twins:
       s.seed=None
       s.layout=None
      s.submit(p)
      if twins or s.twins:s.angle=215
      s.twins=twins
      s.anchors={};s.pose_rows=[]
      if twins:twin_scene(s,twins=='left')
     due=now()
    elif s.twins and op in ('auto','sort','approach','pick','place'):
     raise ValueError('双红罐场景请按位置下达搬运任务')
    elif op=='transfer':
     with render_lock:task=Task(s,p.get('task'),model=s.model,instances=bool(s.twins))
    elif op=='joint':
     start_joint_move(s,p.get('q_rad'))
    elif op=='sort':
     if s.track or not s.cans or s.active or s.paused:raise ValueError('请在分拣场景空闲时启动')
     order=p.get('order',['red','blue','gold'])
     if sorted(order)!=sorted(colors):raise ValueError('颜色顺序错误')
     batch=[n for n in order if n not in s.done]
     if not batch:raise ValueError('已全部完成，重置后再试')
     s.submit(dict(op='auto',color=batch[0]))
     s.batch=batch[1:]
    else:
     if s.batch and op not in ('stop','angle','lock','pause'):raise ValueError('连续分拣中，请先停止')
     s.submit(p)
    reply.put(dict(ok=True,ms=round(1000*(now()-t),2)))
   except Exception as e:
    if s.active and s.cmd is None:s.fault(e)
    reply.put(dict(ok=False,error=str(e)))
  try:
   active=s.active
   if task is not None:
    # Keep the UI camera from replacing the checked detections before IK.
    if task.phase=='planning':
     with render_lock:task.tick(s)
    elif task.tick(s):steps+=1
    if task.phase=='complete':
     if s.twins:
      # Keep displaying the view which actually confirmed the placement.
      with render_lock:
       s.angle=task.record['view']
       monitor(s,list(task.tracks.values()),None,s.tcp_xy)
     task=None
   elif s.tick():steps+=1
   if active and not s.active and s.batch:
    if s.mode=='auto' and s.msg=='放置成功':s.submit(dict(op='home'))
    elif s.mode=='home':pending=now()+.24
    else:s.batch=[]
   if s.batch and not s.active and not s.paused and now()>pending:
    name=s.batch[0]
    if name not in s.detected:
     if now()-pending>1:
      s.angle={215:155,155:180,180:215}[s.angle]
      pending=now()+.24
      s.misses+=1
      if s.misses>=4:raise ValueError('定位超时，请检查场景')
    else:
     s.misses=0
     s.submit(dict(op='auto',color=name))
     s.batch=s.batch[1:]
  except Exception as e:
   traceback.print_exc()
   if task is not None:task.cancel();task=None
   s.batch=[]
   s.fault(e)
  ts=now()
  if ts-last>=1:
   s.rate=round(steps/(ts-last))
   s.fps=round(frames/(ts-last))
   s.vision=round((seen-earlier)/(ts-last))
   s.pace=round(steps*.004/(ts-last),3)
   earlier=seen;frames=steps=0;last=ts
  if ts-lastsend>=.019 or p:
   frames+=1;lastsend=ts
   payload=json.dumps(render_state(s),ensure_ascii=False,separators=(',',':')).encode()
   with cond:
    packet=b'data: '+payload+b'\n\n'
    serial+=1;cond.notify_all()
  due+=.004
  if now()-due>.12:due=now()
  delay=due-now()
  if delay>0:time.sleep(delay)
class HTTP(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def send(self,content,kind='application/json',code=200):
  self.send_response(code)
  self.send_header('Content-Type',kind)
  self.send_header('Cache-Control','no-store')
  self.send_header('Content-Length',str(len(content)))
  self.send_header('X-Frame-Options','DENY')
  self.end_headers()
  self.wfile.write(content)
 def do_GET(self):
  global last_view
  path=urlsplit(self.path).path
  if self.headers.get('Host')!=HOST:return self.send(b'',code=403)
  if path=='/events':
   self.send_response(200)
   self.send_header('Content-Type','text/event-stream')
   self.send_header('Cache-Control','no-cache')
   self.end_headers()
   prev=0
   try:
    while True:
     last_view=now()
     with cond:
      if not cond.wait_for(lambda:prev!=serial,2):continue
      prev=serial;buf=packet
     self.wfile.write(buf)
   except OSError:pass
  elif path=='/mesh':self.send(mesh,'application/octet-stream')
  elif path in ('/','/style.css','/app.js','/three.js','/render.js'):
   name=path[1:] or 'index.html'
   kind='text/'+{'js':'javascript','css':'css','html':'html'}[name.split('.')[-1]]
   self.send((ROOT/name).read_bytes(),kind+'; charset=utf-8')
  else:self.send(b'',code=404)
 def do_POST(self):
  if (self.headers.get('Host')!=HOST or self.headers.get('Origin')!=URL or self.headers.get('Content-Type')!='application/json' or self.path!='/action'):return self.send(b'',code=403)
  try:
   size=int(self.headers.get('Content-Length','0'))
   if size>1024 or size<=0:raise ValueError()
   p=json.loads(self.rfile.read(size))
   if not isinstance(p,dict) or not isinstance(p.get('op'),str):raise ValueError()
   out=queue.Queue(1)
   commands.put_nowait((p,out,now()))
   answer=out.get(timeout=6)
   print(json.dumps(dict(request=p,reply=answer),ensure_ascii=False),flush=True)
   self.send(json.dumps(answer).encode())
  except Exception:self.send(b'{}',code=400)
if __name__=='__main__':
 sys.stdout.reconfigure(encoding='utf-8',errors='replace')
 from urllib.request import urlopen
 port=int(os.environ.get('ORBIT_PORT',8767))
 HOST='127.0.0.1:'+str(port)
 URL='http://'+HOST
 try:server=ThreadingHTTPServer(('127.0.0.1',port),HTTP)
 except OSError:
  if '--open' in sys.argv and b'ORBIT' in urlopen(URL,timeout=3).read(2048):
   webbrowser.open(URL)
   sys.exit(0)
  raise
 task=None
 s=Recovery('--qwen' in sys.argv)
 s.tcp_xy=[0,0]
 s.twins='';s.seed=None;s.anchors={};s.pose_rows=[]
 s.vision=0;s.pace=0;s.batch=[];s.misses=0
 indices,mesh=assets(s.b.model)
 cond=Condition();commands=queue.Queue(8);render_lock=threading.Lock()
 serial=seen=0
 last_view=now()
 for fn in [control,eyes]:Thread(target=fn,daemon=True).start()
 print('ORBIT',URL,flush=True)
 if '--open' in sys.argv:webbrowser.open(URL)
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
