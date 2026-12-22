from recover import *
from joint_control import joint_state, start_joint_move
from task_run import Task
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
 if not s.track:z['arm']=joint_state(s)
 if task is not None:z['active']=True
 z.update(mesh=[pose(d.geom_xpos[i],d.geom_xmat[i]) for i in indices],
          bodies=[pose(d.body(n).xpos,d.body(n).xmat) for n in names],
          wrist=pose(d.cam('left_wrist').xpos,d.cam('left_wrist').xmat),
          detected=s.detected,vision=s.vision,pace=s.pace,batch=s.batch)
 return z
def sense(b,angle,cans,track):
 f=look(b,angle)
 return f,detect(f,cans),observe(b)[1:] if track else (None,False)
SOFTWARE = '--software' in sys.argv
VIEWS = {
 '/camera/front': (.86, 215, -46),
 '/camera/side': (.88, 155, -37),
 '/camera/top': (.76, 180, -87),
 '/camera/wide': (1.35, 220, -35),
 '/camera/wrist': None,
}

def camera_jpeg(b, view):
 # Called only on the backend's EGL thread. Never change the perception camera.
 camera='left_wrist'
 if view is not None:
  camera=mujoco.MjvCamera()
  camera.lookat[:]=[.29,.255,.12]
  camera.distance,camera.azimuth,camera.elevation=view
 renderer=b._rend()
 with b.lock:
  renderer.update_scene(b.data,camera=camera,scene_option=b._opt)
 rgb=renderer.render()
 ok,jpeg=cv2.imencode('.jpg',cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,86])
 if not ok:raise RuntimeError('JPEG encoding failed')
 return jpeg.tobytes()

def sample_sync():
 global seen
 b=s.b
 with render_lock:
  f,det,(obs,backup)=b._on_render_thread(sense,b,s.angle,s.cans,s.track)
 # Simulation time is frozen throughout capture, as in trial.run.
 s.snapshot=f,det,now()
 s.sight=now()
 s.detected=det
 s.see(obs)
 if backup:s.backups+=1
 seen+=1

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
    s.detected=det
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
 sample_tick=0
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
     with render_lock:s.submit(p)
     due=now()
    elif op=='transfer':
     task=Task(s,p.get('task'),model=s.model)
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
   if SOFTWARE:
    if sample_tick%13==0 or s.stage=='observe' or (p and p.get('op')=='reset'):
     sample_sync()
     due=now()
    sample_tick+=1
   active=s.active
   if task is not None:
    # Keep the UI camera from replacing the checked detections before IK.
    if task.phase=='planning':
     with render_lock:task.tick(s)
    elif task.tick(s):steps+=1
    if task.phase=='complete':task=None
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
  if SOFTWARE and path in VIEWS:
   with render_lock:
    b=s.b
    image=b._on_render_thread(camera_jpeg,b,VIEWS[path])
   return self.send(image,'image/jpeg')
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
   if SOFTWARE and name=='render.js':name='software.js'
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
 s.vision=0;s.pace=0;s.batch=[];s.misses=0
 indices,mesh=assets(s.b.model)
 cond=Condition();commands=queue.Queue(8);render_lock=threading.Lock()
 serial=seen=0
 last_view=now()
 for fn in ([control] if SOFTWARE else [control,eyes]):Thread(target=fn,daemon=True).start()
 print('ORBIT',URL,flush=True)
 if '--open' in sys.argv:webbrowser.open(URL)
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
