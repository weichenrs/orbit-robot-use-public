from orbit.simulation.engine import *
DROP=(.225,.26)
def scene_markers(scene):
 def box(x,y,z,a,b,h,col):
  g=scene.geoms[scene.ngeom]
  mujoco.mjv_initGeom(g,mujoco.mjtGeom.mjGEOM_BOX,np.array([a,b,h]),np.array([x,y,z]),np.eye(3).ravel(),np.array([*col,1],np.float32))
  scene.ngeom+=1
 x,y=DROP
 box(x,y,.00012,.05,.05,.0001,(.145,.35,.34))
 for i in (-1,1):
  for j in (-1,1):
   for k in (0,1):
    box(x+i*(.05-k*.010),y+j*(.04+k*.010),.00036,.0014+k*.01,.0114-k*.01,.00012,(.28,1,.78))
 for k in (0,1):
  box(x,y,.00045,.0008+.008*k,.0088-.008*k,.00015,(.28,1,.78))
def look(b,angle=215):
 r=b._rend()
 cam=mujoco.MjvCamera()
 cam.lookat[:]=[.29,.255,.106]
 cam.distance,cam.azimuth,cam.elevation=.715,angle,-55
 if angle==19:
  cam.lookat[:]=[.201,.26,.022]
  cam.distance,cam.elevation=.60,-74
 if angle==97:
  cam.lookat[:]=[.164,.26,.015]
  cam.distance,cam.elevation=.55,-49
 with b.lock:
  r.update_scene(b.data,camera=cam,scene_option=b._opt)
  t=b.data.time
 # display overlays are separate from the RGB-D sensor
 cc=r.scene.camera
 a=cc[0]
 f=a.forward.copy()
 up=a.up.copy()
 T=np.eye(4)
 T[:3,:3]=np.stack([np.cross(f,up),-up,f],axis=1)
 T[:3,3]=(a.pos+cc[1].pos)/2
 rgb=r.render().copy()
 r.enable_depth_rendering()
 dep=r.render().copy()
 r.disable_depth_rendering()
 fy=480*a.frustum_near/(a.frustum_top-a.frustum_bottom)
 K=np.array([[fy,0,320.],[0,fy,240.],[0,0,1.]])
 return robot.Frame(dict(K=K,T=T,t=t,rgb=rgb,depth=dep))
def detect(f,cans=True):
 hsv=cv2.cvtColor(f.rgb,cv2.COLOR_RGB2HSV)
 mask=cv2.inRange(hsv,(0,145,65),(180,255,255))>0
 v,u=np.nonzero(mask)
 z=f.depth[v,u]
 pts=np.stack([(u+.5-320)*z/f.K[0,0],(v+.5-240)*z/f.K[1,1],z],axis=1)@f.T[:3,:3].T+f.T[:3,3]
 h=hsv[v,u,0]
 valid=(abs(pts[:,2]-(.064 if cans else .04))<.0006)&(pts[:,0]>.15)&(pts[:,0]<.46)&(pts[:,1]>.10)&(pts[:,1]<.42)
 res={}
 for n,m in [('red',(h<9)|(h>169)),('blue',(h>101)&(h<140)),('gold',(h>=12)&(h<40))]:
  sel=valid&m
  if sel.sum()<150:continue
  p=pts[sel]
  lo,hi=np.percentile(p,[1,99],axis=0)
  if min(hi[:2]-lo[:2])<.032:continue
  res[n]=dict(xyz=((lo+hi)*500).round(2).tolist(),uv=[round(float(np.mean(u[sel]))),round(float(np.mean(v[sel])))])
 return res
def both(b,angle,cans=True):
 f=look(b,angle)
 w=b._render_cameras(['left_wrist'],False)['left_wrist']
 return f,w,detect(f,cans)
if __name__=='__main__':
 b,c=build()
 for i in range(50): c.tick()
 for a in [215,155,180]:
  f,w,det=b._on_render_thread(both,b,a)
  cv2.imwrite('work/'+str(a)+'c.jpg',f.rgb[:,:,::-1])
  print(det)
 t=time.perf_counter()
 for i in range(40):b._on_render_thread(both,b,215)
 print(40/(time.perf_counter()-t))
 b.close()
