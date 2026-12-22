# ORBIT · 从任务理解到关节抓放

开发进度、验收记录和待办见 [开发计划](docs/DEVELOPMENT.md)。当前包含静态桌面搬运和原有的移动托盘抓空恢复两条路径。


## ORBIT 05 · 实验准备

[源码分析、开发计划、配对实验和 Windows 指南](docs/ORBIT05.md)。运行 `python compare05.py runs/rules` 测两种规则策略。Windows 在已有环境双击 `Compare05.cmd` 同时检查本机视觉模型。未找到可用服务时不生成 C 组分数。

## ORBIT 04 · 主动观察

[实验说明与实测图片](docs/observe04/README.md) · 在已安装依赖的环境运行 `python observe04.py runs/observe --case occluded`。移除 `--case occluded` 运行六场景。默认本地规则，显式传入 `--qwen` 才请求模型。沿用移动托盘控制，独立命令行入口，不改变原操作台。

## 运行

- Windows 下先准备根目录的 .venv 及依赖，再双击 Start.cmd。浏览器访问 [本机操作台](http://127.0.0.1:8767/)。启动器只使用现有隔离环境，源码包不含解释器和依赖。服务在没有页面和任务时暂停更新。同一端口只开一个实例，切换模型模式前先退出原进程。
- Linux 使用单独的 Python 3.12 仿真环境。先确认可用的 OpenGL/EGL 驱动，浏览器需 WebGL。已在 Linux、Python 3.12、MuJoCo 3.17.0 和 EGL 下运行仿真。按环境使用已批准的依赖源或预制的 Linux wheel 目录。Windows 的 wheel 不适用。首次启动需能在项目内写入模型缓存。
- 仿真和 vLLM 可以使用两个独立的 Python 环境。若共用显卡，需为 MuJoCo 渲染及其他进程保留显存。先运行仿真，再独立核对模型推理，最后联调。操作台只监听回环地址。推理服务可以单独配置。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-linux.txt
export MUJOCO_GL=egl
python trial.py baseline-01
python test_adapter.py
bash start.sh
```

trial.py 的输出目录名必须尚未使用。六组默认场景包含正常抓取、三色一次移位重试、关闭重试和再次受扰。最后两种情形预期停止。单次实验保存 start.jpg，发生重试时保存 retry.jpg，audit.json 中 hold 每行包括仿真时间、托盘垂直支撑力 N、中心偏差 mm 和本步是否合格。test_adapter.py 临时启用本机随机端口的模拟服务，测试无效输出、选择红罐和重新抓取，全程无真实模型。

## 静态桌面搬运

切到「饮料罐分拣」，在快捷指令框输入「把画面最右边的罐子移到桌面中央」。在「手动控制」中可读取六轴实测角度，再提交绝对关节目标。界面用度，接口用弧度。关节限位不保证路径无碰撞。仅用于仿真，详见 [关节控制](JOINTS.md)。

也可独立运行以下命令。输出目录必须未使用。每一步保存观察图、目标选择、关节轨迹和验收数据，整轮结果看 `result.json` 的 `verified`。

```bash
export MUJOCO_GL=egl
python task_run.py '把画面最右边的罐子移到桌面中央' runs/right
python task_run.py '先把红罐放到右后方，再将黄罐移到左后方' runs/two
```

本地模式按中文句式解析颜色或画面方位，支持用「再」「然后」「接着」串联一至三步。每步需要明确的罐和桌面区域。使用 `--qwen` 后，每步交给视觉模型选择编号和区域，模型可弃权。两条路径都使用固定观察视角、RGB-D 定位和本地逆运动学，先检查落点占用，再执行抓放，最后复位重拍。默认要求三个异色直立罐均可分辨。未通过的步骤会终止余下任务，已经完成的搬运保留。

### 同色实例与罐体姿态

在操作台场景菜单选择「双红罐 · 布局 A」或「双红罐 · 布局 B」。输入「把最右边的红罐移到中央」。画面标签与侧栏共用实例编号，左右以固定 RGB-D 相机为准。侧栏显示倾角和可抓性。只有双指接触且处于抬升、搬运或下放阶段才允许夹持推算。看不清时隐藏对应的三维标签，落点仍须复拍确认。

「打乱布局」会显示随机种子。使用相同布局类型与种子可在命令行复现，A 对应 right，B 对应 left。重置会清空实例编号关联。

```bash
python task_run.py '把最右边的红罐移到中央' runs/red-right --twins right
python task_run.py '把最左边的红罐移到左后' runs/red-left --twins left
python task_run.py '把蓝罐移到中央' runs/pose --instances
python twin_probe.py runs/twins --seed 42
python task_run.py '把最右边的红罐移到中央' runs/seed0 --twins right --seed 0
python tracking_eval.py runs/tracking --seeds 0 1 2
```

`--instances` 为静态任务启用独立 RGB-D 实例与端盖拟合。`--twins` 根据指定配色把另一个罐改成红色，打乱后其位置可变。两个红罐只说「把红罐移到中央」会在运动前拒绝。查看 `result.json` 的 `observations`，其中 `xyz` 为端盖中心（毫米），`axis` 为轴向，`tilt` 为倾角（度）。端盖不可读时只估计体轴，不据此抓取。普通分拣和移动托盘仍走原路径。

`twin_probe.py` 默认只生成八张公开仿真测试图与答案表。按 [模型接入](TRANSPORT.md) 配置后，在新目录加 `--qwen` 评估编号选择。通过后可对上述搬运命令加 `--qwen` 测试完整动作。详见 [实验记录](docs/DEVELOPMENT.md)。

## 启用 Qwen

先按 [PROBE.md](PROBE.md) 核对视觉输入、缺失目标和延迟。仅在显式启用时请求推理服务。默认使用回环地址上的 vLLM，远端网关与可选鉴权见 [模型接入](TRANSPORT.md)。操作台中的文字任务最多 100 字，随仿真视图送入模型。使用公开测试指令即可。抓空恢复中的「QWEN」或静态场景中的「模型搬运」表示启用了请求路径，模型名由 ORBIT_MODEL 决定。错误会停止该轮，程序不会改用本地规则假装模型完成了操作。

```bash
export MUJOCO_GL=egl
export ORBIT_MODEL=Qwen/Qwen3.8-27B-FP8
python probe.py --qwen --repeat 5
python task_run.py '把画面最右边的罐子移到中央' runs/model --qwen
python trial.py model-01 --qwen
bash start.sh --qwen
```

在「抓空恢复」场景，建议先选「不干扰」，在文字框输入「拿画面中罐顶中心最靠右的饮料罐」。模型看到的是 samples/0.jpg 对应的固定相机视角（默认布局最右为蓝罐），网页主视角可旋转。按颜色按钮时还会核对返回颜色。成功后切换「首次推开」，看模型在退回原位后是否决定 retry。控制台只允许每轮重试一次，不能由模型填写坐标、力或速度。目标在最新 RGB-D 中不可见时即停。超时或异常也会停止。trial.py 的模型测试仍按指定颜色发出指令，空间指代能力另看 probe.py。

## 边界和证据

- Windows 和 Linux 已有仿真记录。本分支的网关验收使用模拟响应，真实权重的延迟、兼容性和正确率待测。若修改驱动、依赖或时钟，接触求解和轨迹可能变化。
- 离线 trial.py 在模型推理期间冻结物理时钟并复拍。模型可能因边缘裁切而主动放弃，需逐项查看 summary.json，不能套用本地规则的四次放稳预期。操作台仍按实时模式运行。移动托盘流程只在选罐、重观察两处决策。约 20 Hz 的 RGB-D 定位、三次轨迹更新、250 Hz 控制、500 Hz 物理积分均由仿真端负责。控制器使用标定、颜色、已知罐高和托盘标记。网页渲染及结果验收读取物体位姿。
- 罐为 67 g 刚性圆柱。以四个 92 ms 的短推模拟罐底受扰，每次 0.86 N 并施加相应力矩。扰动设置只控制外力，抓空判断来自夹爪接触。抓取过程中没有瞬移、粘接或重置。抓空时张开、退回，再次读图。若罐已倒下或遭遮挡，停止。保持直立的罐也可能因碰撞或误判失败。
- 移动托盘成功要求罐中心高于桌面 80 mm 的所有物理步都有双指正接触，且超过 100 步。撤手后最后至少 650 步连续满足与左臂脱离、托盘垂直支撑大于 0.45 N、水平误差小于 10 mm、中心高度距 46 mm 小于 1 mm、直立度大于 0.995、相对速度小于 5 mm/s。结尾夹爪力均低于 0.05 N。随行距离另计。
- 采用 [Making RUA Fast](https://github.com/fast-rua/making-rua-fast/tree/1162e7deb6f377b42fee837567d9fdea63e5defd) 的适配子集、[I2RT YAM](https://github.com/i2rt-robotics/i2rt/tree/fe78bae67334b9af0b79833dd8ba141a61767f2a) 和 Three.js r160，保留各自许可。仅供本机仿真，未连接真机或公司系统。

## 实验选项 · 实时编号选罐

在原有 --qwen 启动前设置 ORBIT_INSTANCE=1（PowerShell 用 $env:ORBIT_INSTANCE='1'，Bash 用 export ORBIT_INSTANCE=1）。先运行 python test_adapter.py 可用模拟响应验证编号 2、抓空重试及放置。取消该变量恢复旧流程。仅限本机仿真。

首次选择向模型展示编号框，记录框、编号与 RGB-D 目标的对应关系。框内须恰有一个已识别的罐顶中心，复核时目标移动超过 12 像素则停止。仍依赖三色唯一目标，不支持同色多罐闭环。重试沿用原有颜色确认。Windows 模拟 HTTP 实测成功，真实模型准确率未验证。
