from recover import *
from studio import sense
def benchmark_tick(s):
 # Only offline trials pause the clock. Consume the decision on the same
 # physical tick as a local policy, without advancing the 13-tick sensor cadence.
 if s.model and s.stage=='observe' and s.snapshot and s.snapshot[0].t>=s.observed_after:
  s.choose()
  if s.stage=='infer':
   try:
    s.waiting.result(timeout=planner.LIMIT)
   except TimeoutError as ex:
    raise ValueError('模型超时，已停止') from ex
   # Reacquire from the frozen world rather than re-stamping stale pixels.
   f,det,_=s.b._on_render_thread(sense,s.b,s.angle,True,False)
   s.snapshot=f,det,now()
   s.sight=now();s.detected=det
 return s.tick()

def run(s,d,color,disturb,retry):
 s.submit(dict(op='reset',retry=retry,disturb=disturb))
 s.trace=d
 d.mkdir()
 start=s.n
 for i in range(8000):
  if i%13==0:
   f,det,(obs,backup)=s.b._on_render_thread(sense,s.b,s.angle,True,True)
   s.snapshot=f,det,now()
   s.sight=now();s.detected=det
   s.see(obs)
   if backup:s.backups+=1
  if not i:s.submit(dict(op='auto',color=color))
  try:benchmark_tick(s)
  except Exception as e:
   s.fault(e)
  if not (s.active or s.stage):break
 assert i<7999
 r=dict(case=d.name,phase=s.phase,err=s.error,misses=s.failed,attempts=s.attempt,xy=s.points,mm=s.goal,travel=round(s.path_mm,2),stable=s.stable)
 (d/'audit.json').write_text(json.dumps(dict(result=r,events=[e for e in s.events if e['id']>start],hold=s.audit_rows),ensure_ascii=False,indent=1),encoding='utf8')
 return r
if __name__=='__main__':
 out=Path(sys.argv[1]);out.mkdir()
 s=Recovery('--qwen' in sys.argv)
 data=[]
 try:
  for name,tap,retry in [('red','once',False),('red','once',True),('red','off',True),('blue','once',True),('gold','once',True),('red','twice',True)]:
   key=f'{name}-{tap}-{int(retry)}'
   data.append(run(s,out/key,name,tap,retry))
   (out/'summary.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
 finally:s.b.close()
 if s.model:
  print('Model trial: inspect decisions, abstentions and failures in',out)
  if any(v['err'] and v['err'] not in ('本轮放弃 · 未确认目标','抓空 · 已停止重试') for v in data):
   raise SystemExit(1)
  raise SystemExit(0)
 assert [(v['misses'],v['phase']=='放置成功') for v in data]==[(1,False),(1,True),(0,True),(1,True),(1,True),(2,False)],data
 print('PASS: six recovery scenarios')
