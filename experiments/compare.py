from orbit.control.track import *
def test(s,color,policy,speed,flip,output=None,randomize=False):
 s.submit(dict(op='reset',track=True,policy=policy,speed=speed,flip=flip,random=randomize))
 s.camera()
 observations=[]
 def snap():
  f,obs,backup=s.b._on_render_thread(observe,s.b)
  if backup:s.backups+=1
  s.see(obs)
  if output and len(observations)%40==0:cv2.imwrite(str(output/f'{len(observations):04d}.jpg'),f.rgb[:,:,::-1])
  observations.append([round(s.b.data.time,4),None if obs is None else round(obs[2]*1000,3),round(float(s.b.data.body('shuttle').xpos[1])*1000,3)])
 snap()
 print('OBS',s.samples,s.detected)
 s.submit(dict(op='auto',color=color))
 for i in range(5000):
  if i%13==0:snap()
  if not s.active:break
  s.tick()
 assert not s.active
 report=dict(result=s.events[-1],observations=observations,hold=s.audit_rows)
 if output:(output/'audit.json').write_text(json.dumps(report,ensure_ascii=False),encoding='utf8')
 return report
if __name__=='__main__':
 s=Pursuit()
 try:
  for k in ['stale','coast','live']:
   out=Path(sys.argv[1])/k if len(sys.argv)>1 else None
   if out:out.mkdir(parents=True)
   r=test(s,'red',k,14,True,out)['result']
   print(k,r['note'],r['err_mm'],r['travel_mm'])
   assert r['note']==('放置成功' if k=='live' else '放置未通过'), r
   if k=='live':assert r['travel_mm']>15 and r['stable_steps']>=650, r
  print('PASS: moving tray + two expected misses')
 finally:s.b.close()
