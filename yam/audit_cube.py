import csv,os,json,mujoco as mj,numpy as np
from pathlib import Path
f=None
def record(m,d):
 global f,w,b,q
 if f is None:
  root=Path(os.environ['TRACE'])
  b=m.body('cube').id
  j=m.body_jntadr[b]
  q=m.jnt_qposadr[j]
  (root/'model.json').write_text(json.dumps(dict(joint=str(mj.mjtJoint(m.jnt_type[j]).name),mass=float(m.body_mass[b]),gravity=m.opt.gravity.tolist(),dt=m.opt.timestep,equalities=[[m.eq(i).name,int(m.eq_type[i]),int(m.eq_obj1id[i]),int(m.eq_obj2id[i])] for i in range(m.neq)],cube=int(b),cams=[m.cam(i).name for i in range(m.ncam)]),indent=2))
  f=open(root/'steps.csv','w',newline='')
  w=csv.writer(f)
  w.writerow(['t','z','contacts_body_geom_N_gap_m','qpos'])
 contacts=[]
 for i,c in enumerate(d.contact):
  a,h=m.geom_bodyid[c.geom]
  if b not in (a,h): continue
  v=np.zeros(6)
  mj.mj_contactForce(m,d,i,v)
  k=int(a==b)
  contacts.append([m.body((a,h)[k]).name,m.geom(c.geom[k]).name,round(float(v[0]),6),round(float(c.dist),7)])
 w.writerow([d.time,d.qpos[q+2],json.dumps(contacts),' '.join(map(str,d.qpos))])
 f.flush()
