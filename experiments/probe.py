"""Python standard library only. Sends bundled simulated images to the configured endpoint on --qwen."""
import argparse, json, math, statistics, time
from pathlib import Path
import planner
CASES=[(str(i),'拿画面中罐顶中心最靠右的饮料罐','',n) for i,n in enumerate(['blue','gold','red'])]
CASES += [('retry','拿红罐','red','retry'),('3','拿红罐','red','stop'),('3','拿红罐','','stop')]
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--qwen',action='store_true',required=True)
 p.add_argument('--repeat',type=int,default=1,choices=range(1,21))
 args=p.parse_args()
 rows=[]
 for _ in range(args.repeat):
  for image,goal,previous,expected in CASES:
   jpg=(Path(__file__).resolve().parents[1]/'samples'/(image+'.jpg')).read_bytes()
   t=time.perf_counter()
   try:answer=planner.choose(jpg,goal,previous)
   except Exception as e:answer='ERROR '+str(e)[:90]
   elapsed=round(1000*(time.perf_counter()-t))
   rows.append(dict(image=image,previous=previous,expected=expected,answer=answer,ms=elapsed,ok=answer==expected and elapsed<planner.LIMIT*1000))
 ms=sorted(r['ms'] for r in rows)
 good=sum(r['ok'] for r in rows)
 print(json.dumps(dict(model=planner.MODEL,passed=good,total=len(rows),median_ms=statistics.median(ms),p95_ms=ms[math.ceil(.95*len(ms))-1],rows=rows),ensure_ascii=False,indent=2))
 raise SystemExit(int(good!=len(rows)))
