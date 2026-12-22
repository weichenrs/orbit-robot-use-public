from experiments.compare import *
s=Pursuit()
out=Path(sys.argv[1])
out.mkdir()
results=[]
try:
 for color,speed,flip in [('red',14,True),('gold',10,True),('blue',18,True),('blue',10,False),('red',14,False),('gold',18,False)]:
  for mode in ('stale','coast','live'):
   key=f'{color}-{speed}-{"reverse" if flip else "forward"}-{mode}'
   d=out/key;d.mkdir()
   try:
    data=test(s,color,mode,speed,flip,d)
    v=data['result']
    obs=data['observations']
    v.update(valid=sum(x[1] is not None for x in obs),total=len(obs),marker_mae_mm=round(float(np.mean([abs(x[1]-x[2]) for x in obs if x[1] is not None])),4))
   except Exception as e:
    v=dict(note='error',error=str(e),phase=s.phase)
   results.append(dict(case=key,**v))
   (out/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
finally:s.b.close()
