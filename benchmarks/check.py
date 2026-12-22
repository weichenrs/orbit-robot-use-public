"""Replay the five layouts in layouts.json using live RGB-D sensing, no pose labels supplied to controller."""
import sys, json, time
from pathlib import Path
from control import Station, BINS, np
root=Path(__file__).parent
def task(op):
 s.submit(op)
 for i in range(6000):
  if not s.active:return
  s.tick()
 raise RuntimeError('timeout')
def record_block(n):
 for a in (215,155,180):
  s.angle=a
  if n in s.camera()[1]:break
 task({'op':'auto','color':n})
 result=s.events[-1]
 assert result['note']=='放置成功',result
 task({'op':'home'})
 return dict(color=n,**result)
if __name__=='__main__':
 s=Station()
 out=[]
 try:
  for i,layout in enumerate(json.loads((root/'layouts.json').read_text())):
   s.layout=layout
   s.reset()
   records=[record_block(n) for n in ['red','blue','gold']]
   for n in BINS:
    pose=s.b.object_pose(n)
    assert np.linalg.norm(pose[:3,3]-[*BINS[n],.032])<.01 and pose[2,2]>.995
   out.append(dict(layout=i,records=records))
  s.submit({'op':'reset','cans':False})
  s.camera()
  task({'op':'auto','color':'red'})
  assert s.events[-1]['note']=='放置成功'
  s.reset()
  task({'op':'jog','mm':[5,0,0]})
  assert abs(s.state()['xyz'][0]-341.9)<.5
  s.submit({'op':'pause'})
  t=s.b.data.time
  for _ in range(100):s.tick()
  assert t==s.b.data.time
  print('PASS: 15 placements + cube + jog + pause')
  if len(sys.argv)>1:
   with open(sys.argv[1],'x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2)
 finally:s.b.close()
