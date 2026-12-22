import argparse, csv, dataclasses, json, math, os, random, socket, subprocess, sys, time, traceback
from pathlib import Path
import numpy as np
from PIL import Image
import robot
ROOT = Path(__file__).resolve().parent

def dump(path, value):
    path.write_text(json.dumps(value, indent=2, default=lambda x: np.asarray(x).tolist()), encoding="utf8")

def server(seed):
    import tasks
    from robotd import server as entry
    task = tasks.get("pick_cube")
    original = task.scene
    original_eval = task.evaluate

    from preview import scene
    cfg=scene(seed)
    task.scene=lambda:cfg
    def evaluate(b):
        res=original_eval(b)
        res["other_displacements_m"]={o.name:float(np.linalg.norm(b.object_pose(o.name)[:3,3]-o.pos)) for o in cfg.objects[1:]}
        return res
    task.evaluate=evaluate
    assert sys.argv[3:7]==["--sim","yam","--scene","pick_cube"] and sys.argv[8].startswith("tcp:127.0.0.1:")
    sys.argv = [sys.argv[0], *sys.argv[3:]]
    entry.main()

def cameras(r, out, label):
    frames = r.cameras(["top","left_wrist"], depth=True)
    for name, f in frames.items():
        Image.fromarray(f.rgb).save(out / (label+"_"+name+".png"))
        np.save(out / (label+"_"+name+".npy"), f.depth)
        dump(out/(label+"_"+name+".json"),dict(K=f.K,T=f.T,t=f.t))
    return frames

def policy(r,out):
    f = cameras(r,out,"00_before")["top"]

    a=json.loads((out/"decision.json").read_text())
    t0=r.state().t
    w=time.perf_counter()
    time.sleep(2)
    t1=r.state().t
    dump(out/"wait.json",dict(wall=time.perf_counter()-w,sim=t1-t0,start=t0,end=t1))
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

def run_batch(root,mode,seeds):
    results=[]
    for s in seeds:
        out=root/mode/s
        out.mkdir(parents=True,exist_ok=False)
        dump(out/"decision.json",dict(pixel_uv=[215,231] if s=="A" else [198,233],instruction="Middle red by horizontal order" if s=="A" else "Red partially hidden by green pillar"))
        trace=out/"audit"
        trace.mkdir()
        with socket.socket() as so:
            so.bind(("127.0.0.1",0))
            addr="tcp:127.0.0.1:"+str(so.getsockname()[1])
        p=None
        start=time.monotonic()
        err=None
        with (out/"server.log").open("w",encoding="utf8") as log:
            try:
                p=subprocess.Popen([sys.executable,"-B","-u",__file__,"server",str(s),"--sim","yam","--scene","pick_cube","--addr",addr,"--record",str(trace),"--ready-file",str(out/"ready"),*(["--realtime"] if mode=="realtime" else [])],env={**os.environ,"TRACE":str(trace)},stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
                for _ in range(180):
                    if (out/"ready").is_file(): break
                    if p.poll() is not None: raise RuntimeError(f"Startup failed: {p.returncode}")
                    time.sleep(.1)
                else: raise TimeoutError("Simulator did not become ready")
                r=robot.connect(addr)
                policy(r,out)
            except Exception as e:
                err=str(e)
                (out/"error.txt").write_text(traceback.format_exc(),encoding="utf8")
            finally:
                if p is not None and p.poll() is None:
                    try:
                        with robot.rpc.connect(addr) as sock:
                            robot.rpc.send(sock,{"op":"shutdown"})
                            robot.rpc.recv(sock)
                        p.wait(timeout=5)
                    except Exception:
                        if p.poll() is None:
                            p.terminate()
                            p.wait(timeout=5)
        row={"seed":s,"error":err,"wall_sec":round(time.monotonic()-start,2)}
        for name,key in (("verdict.json","verdict"),("fixture.json","fixture")):
            f=trace/name
            if f.exists(): row[key]=json.loads(f.read_text())
        if (out/"vision.json").exists(): row["vision"]=json.loads((out/"vision.json").read_text())
        if (trace/"steps.csv").exists() and "verdict" in row:
            counts=[0,0]
            with (trace/"steps.csv").open(newline="") as f:
                for t,z,contacts,_ in list(csv.reader(f))[1:]:
                    if float(t)>row["verdict"]["t"]+1e-8 or float(z)<=.08: continue
                    counts[0]+=1
                    pads={b for b,g,n,d in json.loads(contacts) if n>0 and b in {"left_tip_left","left_tip_right"}}
                    counts[1]+=len(pads)==2
            row["high_steps_total_and_both_pads"]=counts
        results.append(row)
        if (out/"wait.json").exists(): row["wait"]=json.loads((out/"wait.json").read_text())
        v=row.get("verdict",{}).get("verdict",{})
        row["pass"]=bool(not err and v.get("success") and max(v["other_displacements_m"].values())<.005 and counts[0]>0 and counts[0]==counts[1])
        dump(root/mode/"summary.json",results)
        print(json.dumps(row),flush=True)

if __name__=="__main__":

    if sys.argv[1]=="server": server(sys.argv[2])
    else:
        root=Path(sys.argv[1]).resolve()
        root.mkdir()
        for mode in ("lockstep","realtime"):
            run_batch(root,mode,"AB")
        sys.exit(int(not all(r["pass"] for p in root.glob("*/summary.json") for r in json.loads(p.read_text()))))
