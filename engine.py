import math, os, sys, time, json, threading, dataclasses
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BASE=ROOT
os.environ["I2RT_ROOT"]=str(BASE/"i2rt")
sys.path.insert(0,str(BASE/"yam"))
import robot, tasks, cv2, mujoco, numpy as np, audit_cube
from robotd.core.controller import Controller
from robotd.backends.mujoco_sim import MujocoYamBackend
from robotd.robots.yam_station.description import description
from robotd.robots.yam_station.model_files import with_model_files
audit_cube.record=lambda m,d:None
colors={'red':(.94,.12,.06,1),'blue':(.05,.38,.98,1),'gold':(1,.67,.02,1)}
BINS=dict(red=(.201,.26),blue=(.201,.363),gold=(.201,.157))
def build(layout=None,cans=True,track=False):
 cfg=tasks.get("pick_cube").scene()
 base=cfg.objects[0]
 cfg.objects=[dataclasses.replace(base,name=n,rgba=colors[n],pos=(x,y,.02)) for n,(x,y) in zip(colors,layout or [(.38,.26),(.32,.36),(.32,.16)])]
 if cans:
  cfg.objects=[dataclasses.replace(o,shape='cylinder',size=(.020,.032),mass=.067,pos=(*o.pos[:2],.032)) for o in cfg.objects]
  def wall(x,y,w,h):
   cfg.objects.append(dataclasses.replace(base,name='wall'+str(len(cfg.objects)),size=(w,h,.006),fixed=True,pos=(x,y,.006),rgba=(.15,.19,.23,1)))
  if track:
   from robotd.robots.yam_station.scene import Part
   mark=Part('beacon',size=(.012,.016,.002),pos=(-.052,0,.003),rgba=(1,.02,.82,1))
   cfg.objects.append(dataclasses.replace(base,name='shuttle',pos=(.201,.260,.009),fixed=True,
                       size=(.040,.036,.005),rgba=(.18,.29,.36,1),mass=.252,parts=(mark,)))
  else:
   for k in [-1,1]:wall(.201+k*.043,.26,.002,.1565)
   for k in [-1.5,-.5,.5,1.5]:wall(.201,.26+k*.103,.041,.002)
 b=MujocoYamBackend(cfg)
 m=b.model
 if track:
  b.data.joint('rail').qpos[0]=-.084
  mujoco.mj_forward(m,b.data)
 m.vis.headlight.ambient[:]=.36
 m.vis.headlight.diffuse[:]=.32
 m.light_diffuse[0,:]=.43
 m.light_diffuse[1,:]=.20
 m.light_castshadow[1]=False
 m.light_dir[0,:]=[.23,.16,-.96]
 m.vis.quality.shadowsize=2048
 m.geom('table').rgba[:3]=[.33,.395,.46]
 m.mat_rgba[0,:3]=[.13,.17,.22]
 for i in range(m.ngeom):
  n=m.body(m.geom_bodyid[i]).name
  if n.startswith(('left_','right_')) and m.geom_rgba[i,3]>0:
   m.geom_rgba[i,:3]=([.84,.88,.94] if n.endswith(('link3','link5','link1','gripper')) else [.04,.78,.63] if n.endswith('link4') else [.085,.115,.16])
 desc=with_model_files(description(1.),b.kinematics_model())
 c=Controller(b,desc)
 return b,c
def move(x,y,z,speed=None):
 return robot.Move(robot.pose([x,y,z],rpy=[math.pi,0,math.pi]),ee='left',line=speed is not None,speed=speed)
def grip(w):return robot.Gripper("left",w,force=12.)


