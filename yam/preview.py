import dataclasses, json, math, time, sys, hashlib, platform
from pathlib import Path
import robot, tasks, numpy as np, mujoco
from PIL import Image
from robotd.backends.mujoco_sim import MujocoYamBackend
ROOT=Path(__file__).resolve().parent
def dump(path,value):
    path.write_text(json.dumps(value,indent=2,default=lambda x:np.asarray(x).tolist()),encoding="utf8")

def scene(case):
    cfg=tasks.get("pick_cube").scene()
    base=cfg.objects[0]
    def red(name,x,y):
        return dataclasses.replace(base,name=name,pos=(x,y,.02))
    if case=="A":
        cfg.objects=[red("cube",.387,.261),red("red_other",.341,.352),red("red_third",.318,.171)]
    elif case=="B":
        cfg.objects=[red("cube",.382,.302),red("red_other",.342,.185),
            dataclasses.replace(base,name="green_other",pos=(.246,.235,.091),
             size=(.033,.032,.091),mass=.42,rgba=(.10,.75,.18,1))]
    else: raise ValueError(case)
    return cfg

class LocalCamera:
    def __init__(self,b): self.b=b
    def cameras(self,names,depth):
        return {k:robot.Frame(d) for k,d in self.b.cameras(names,depth).items()}

def cameras(r, out, label):
    frames = r.cameras(["top","left_wrist"], depth=True)
    for name, f in frames.items():
        Image.fromarray(f.rgb).save(out / (label+"_"+name+".png"))
        np.save(out / (label+"_"+name+".npy"), f.depth)
        dump(out/(label+"_"+name+".json"),dict(K=f.K,T=f.T,t=f.t))
    return frames

def policy(r,out):
    f = cameras(r,out,"00_before")["top"]
    decision=out/"decision.json"
    print("OBSERVATION_READY", out/"00_before_top.png", flush=True)
    for _ in range(420):
        if decision.exists(): break
        time.sleep(.5)
    else: raise TimeoutError("No visual selection received")
    a=json.loads(decision.read_text(encoding="utf-8-sig"))
    u,v=a["pixel_uv"]
    mask=np.zeros(f.depth.shape,bool)
    mask[v-2:v+3,u-2:u+3]=True
    points=f.points(mask)
    x,y,z=np.median(points,axis=0)
    if not(.26<x<.46 and .14<y<.40 and .025<z<.055):
        raise RuntimeError(f"Selected point outside simulated tabletop: {[x,y,z]}")
    dump(out/"vision.json", {"model_selected_pixel":[u,v],"natural_language":a["instruction"],"estimated_top_xyz_m":[x,y,z],"uses_fixture_truth":False})
    rpy=[math.pi,0,math.pi]
    def move(h,line=False,speed=None):
        return r.move(robot.pose([x,y,h],rpy=rpy),ee="left",line=line,**({"speed":speed} if speed else {}))
    r.gripper("left",.07)
    move(.10)
    cameras(r,out,"01_approach")
    move(z-.029,True,.065)
    closed=r.gripper("left",0.0)
    cameras(r,out,"02_close")
    width=r.state().grippers["left"]["width"]
    if not (.029<width<.051):
        raise RuntimeError(f"Unexpected held width: {width:.4f} m")
    move(.142,True,.085)
    cameras(r,out,"03_lift")
    dump(out/"observed_finish.json",{"closed":str(closed),"held_width_m":r.state().grippers["left"]["width"]})
    r.finish("Model-selected red cube using relative visual position; fixed grasp primitive")


if __name__=="__main__":
    root=ROOT/sys.argv[1]
    root.mkdir()
    for case in "AB":
        out=root/case
        out.mkdir()
        start=time.perf_counter()
        b=MujocoYamBackend(scene(case),realtime=False)
        try:
            f=cameras(LocalCamera(b),out,"00_before")["top"]
            assert f.rgb.shape==(480,640,3) and f.t==0
            dump(out/"render.json",dict(render_wall_s=time.perf_counter()-start,sim_s=f.t,python=platform.python_version(),mujoco=mujoco.__version__,numpy=np.__version__,command="python -B preview.py "+sys.argv[1]))
        finally: b.close()
    dump(root/"sha256.json",{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),ROOT/"distractors.original.py",*root.glob("*/*")]})


