# 先复现外部策略 · LIBERO

共复测四种方法、五份公开策略权重，保留 123 局正式结果。SmolVLA 与 X-VLA 都覆盖了四个套件的 40 个任务。下表每题只取首局，使用各自的公开评测设置，供后续复测核对。

| 策略 | Spatial | Object | Goal | LIBERO-10 |
|---|---:|---:|---:|---:|
| SmolVLA | 10/10 | 10/10 | 8/10 | 6/10 |
| X-VLA | 10/10 | 10/10 | 10/10 | 9/10 |

公开策略已在先前 Orbit 测过的两道取碗任务上完成闭环。SmolVLA 在 Spatial 03 成功 3/3，在 Spatial 06 成功 2/3。说明这两题有可运行的外部参照。两题的七条成功轨迹都在第 92–101 个控制步结束，未用完旧实验的 220 步额度。先前 VLM 工具调用实验用不同的相机输入、动作接口和控制预算，不能据此计算 Orbit 增益。

[逐局记录](external.csv) · [复测入口](external.py) · [统计复核](external_report.py) · [公司端指令](COMPANY.md)

## 分项复测与来源

下表只计正式批次，task_id 从 0 开始。每批按下方命令连续执行，机器人动作全由已发布策略产生。没有人工点选、目标坐标、任务脚本、Orbit 或临时重试。

| 公开权重 | LIBERO 任务 | 本机成功 | 参照及差异 |
|---|---|---:|---|
| [ACT 100k](https://huggingface.co/AmberHyunKIM/act_libero_goal_task0) | Goal 0 拉开中间抽屉 | 9/10 | 卡片 10/10。本机第 6 局失败 |
| [ACT 20k](https://huggingface.co/AmberHyunKIM/act_libero_goal_task0_20k) | Goal 0 | 8/10 | 卡片 6/10。本机第 4、5 局失败 |
| [SmolVLA](https://huggingface.co/lerobot/smolvla_libero) | Spatial 2、5 | 3/3、2/3 | 与旧实验同题，第二题第 3 局失败。小样本，不推断全套件 |
| SmolVLA | Goal 0 | 10/10 | 使用同一抽屉任务的十局设置，不代表整个 Goal |
| SmolVLA | Goal、Spatial 每题首局 | 8/10、10/10 | 复用上面三题的首局，补齐其余任务 |
| [X-VLA](https://huggingface.co/lerobot/xvla-libero) | Goal、Spatial | 10/10、10/10 | 各题一局，绝对控制，800 步上限 |
| [Diffusion Policy](https://huggingface.co/iFaz/diffusion-libero_goal-seed3-15000) | Goal 0–9 | 0/10 | 与卡片同为零。批大小有差异，不据此否定整个方法 |

在十道长程任务 LIBERO-10 上，SmolVLA 为 **6/10**，X-VLA 为 **9/10**。原版各跑一局。第 3 题要求把黑碗放入底层抽屉再关上，SmolVLA 第 222 步完成，X-VLA 用满 800 步仍未完成。第 2 题要求打开炉灶并把摩卡壶放上去，结果相反。两项差异都需要多初态复核。

另做过四个单局冒烟，Goal 0 上 ACT 100k、SmolVLA、X-VLA 成功，Diffusion Policy 失败。冒烟不计入表格或逐局 CSV。这里复现的是已训练策略的评测，没有从头训练，也没有复现整篇论文的全套得分。

## 按原版任务核对首局

每个套件的十个任务都跑，取各题 episode=0。下面是覆盖情况，不能作为多初态平均成功率。首局与上表的重复测试有交集，不能相加。Spatial 的共同目标是将黑碗放入盘中，简述列只写碗的起点。Object 的共同目标是把指定物体放进篮子，简述列只写物体。横线表示不在检查点的复测范围。任务顺序见 [LIBERO 任务清单](https://github.com/Lifelong-Robot-Learning/LIBERO/blob/8f1084e3132a39270c3a13ebe37270a43ece2a01/libero/libero/benchmark/libero_suite_task_map.py)。

| 套件 | 任务编号与简述 | SmolVLA | X-VLA | Diffusion |
|---|---|:---:|:---:|:---:|
| Goal | 0 · 拉开中间抽屉 | 成功 | 成功 | 失败 |
| Goal | 1 · 碗放上炉灶 | 成功 | 成功 | 失败 |
| Goal | 2 · 酒瓶放到柜顶 | 成功 | 成功 | 失败 |
| Goal | 3 · 开上层抽屉并放碗 | 成功 | 成功 | 失败 |
| Goal | 4 · 碗放到柜顶 | 成功 | 成功 | 失败 |
| Goal | 5 · 盘子推到炉灶前 | 失败 | 成功 | 失败 |
| Goal | 6 · 奶油奶酪放碗里 | 失败 | 成功 | 失败 |
| Goal | 7 · 开炉灶 | 成功 | 成功 | 失败 |
| Goal | 8 · 碗放入盘子 | 成功 | 成功 | 失败 |
| Goal | 9 · 酒瓶放到架上 | 成功 | 成功 | 失败 |
| **Goal** | **各题首局** | **8/10** | **10/10** | **0/10** |
| Spatial | 0 · 盘子和烤盅之间 | 成功 | 成功 | — |
| Spatial | 1 · 烤盅旁 | 成功 | 成功 | — |
| Spatial | 2 · 桌面中央 | 成功 | 成功 | — |
| Spatial | 3 · 饼干盒上 | 成功 | 成功 | — |
| Spatial | 4 · 柜子上层抽屉内 | 成功 | 成功 | — |
| Spatial | 5 · 烤盅上 | 成功 | 成功 | — |
| Spatial | 6 · 饼干盒旁 | 成功 | 成功 | — |
| Spatial | 7 · 炉灶上 | 成功 | 成功 | — |
| Spatial | 8 · 盘子旁 | 成功 | 成功 | — |
| Spatial | 9 · 柜子顶上 | 成功 | 成功 | — |
| **Spatial** | **各题首局** | **10/10** | **10/10** | — |
| Object | 0 · 字母汤 | 成功 | 成功 | — |
| Object | 1 · 奶油奶酪 | 成功 | 成功 | — |
| Object | 2 · 沙拉酱 | 成功 | 成功 | — |
| Object | 3 · 烧烤酱 | 成功 | 成功 | — |
| Object | 4 · 番茄沙司（ketchup） | 成功 | 成功 | — |
| Object | 5 · 番茄酱（tomato sauce） | 成功 | 成功 | — |
| Object | 6 · 黄油 | 成功 | 成功 | — |
| Object | 7 · 牛奶 | 成功 | 成功 | — |
| Object | 8 · 巧克力布丁 | 成功 | 成功 | — |
| Object | 9 · 橙汁 | 成功 | 成功 | — |
| **Object** | **各题首局** | **10/10** | **10/10** | — |
| LIBERO-10 | 0 · 字母汤与番茄酱入篮 | 失败 | 成功 | — |
| LIBERO-10 | 1 · 奶油奶酪和黄油入篮 | 成功 | 成功 | — |
| LIBERO-10 | 2 · 开炉灶并放上摩卡壶 | 失败 | 成功 | — |
| LIBERO-10 | 3 · 黑碗放入底层抽屉并关上 | 成功 | 失败 | — |
| LIBERO-10 | 4 · 两个杯子按颜色分放左右盘 | 成功 | 成功 | — |
| LIBERO-10 | 5 · 书放进收纳架后格 | 成功 | 成功 | — |
| LIBERO-10 | 6 · 白杯放盘上，布丁放盘右侧 | 失败 | 成功 | — |
| LIBERO-10 | 7 · 字母汤和奶油奶酪入篮 | 失败 | 成功 | — |
| LIBERO-10 | 8 · 两只摩卡壶放上炉灶 | 成功 | 成功 | — |
| LIBERO-10 | 9 · 黄白杯放入微波炉并关门 | 成功 | 成功 | — |
| **LIBERO-10** | **各题首局** | **6/10** | **9/10** | — |

SmolVLA 在 Goal 5、6 的首局用满 300 步仍失败。只看首局会漏掉 Spatial 5 的第三局失败。后续扩样要同时覆盖成功题与失败题，不按观察到的分数挑题。

## 怎么看控制预算

`video_frames` 来自本地原版评测录像。0.4.4 在 reset 后记录首帧，每步一次回调，导出时截取前 `done_index + 1` 帧。批大小 1 时帧数可用于核对发出的动作步数，包含初始图像，末帧不一定就是最终状态。初态稳定用的十次空动作在回调之前。这里按 OpenCV 实际读取帧数和容器声明长度双重核对。成功仍只看环境判定。

- 原来两道取碗任务，SmolVLA 的 5 次成功分别为 97、97、94、92、93 步，一次失败耗尽 280 步。X-VLA 两次成功为 101、99 步。至少对这些外部策略，完成取碗不需要额外延长 220 步上限。
- X-VLA 在 Goal 十题的成功轨迹长 77–178 步。额外的 800 步上限在这些具体轨迹上没有用满。不能由此推断给通用 VLM 更多步数会产生相同结果。
- LIBERO-10 的 15 次成功中，11 次发生在第 220 步之后，其中 SmolVLA 占 4 次，X-VLA 占 7 次。若把原有的统一 220 步截止点搬到长程套件，按已记录轨迹会漏掉这些成功。后续保留原生预算，单列不同截止点的成功数。

## 复现检查

逐局复核前先检查官方进程是否正常结束，是否出现权重缺失或多余、异常回溯。复核脚本拒绝缺局、重复局、奖励与成功标记不符，以及逐局推算与上游汇总不符的结果。五套离线配置已从原始下载文件重新生成并与实跑配置对照，除本地路径前缀外一致。另对照独立安装副本，确认评测入口、环境工厂、LIBERO 适配器和四个策略的模型实现文件相同。

抽查 ACT 留在本机的评测视频，外部相机画面为 256×256。两次运行前四局首帧的平均绝对像素差约为 0.86–1.12，之后约 2.91–4.14。第 4 局恰好是两种 ACT 首次出现不同终止结果的地方。视频有损，像素差只能提示可能的初态错位，不能单独证明状态不同。以后做同策略配对时，应在动作发出前单独核对实际初态，保留原版结果。

## 每项复现的边界

方法出处见 [LIBERO](https://arxiv.org/abs/2306.03310)、[ACT](https://arxiv.org/abs/2304.13705)、[Diffusion Policy](https://arxiv.org/abs/2303.04137)、[SmolVLA](https://arxiv.org/abs/2506.01844) 和 [X-VLA](https://arxiv.org/abs/2510.10274)。上表链接对应实际权重。社区策略与原论文实验要分开引用。这批检查点面向 LIBERO，未做训练集去重或未见任务验证，不应称为零样本泛化。

- ACT 使用同一作者的两个单任务检查点，训练数据为抽屉任务的 43 条示范。遵循两张模型卡的评测命令，种子 1000，批大小 1，十局，明确设置 `n_action_steps=10`。检查点默认会连续执行 100 步。ACT 不读语言，不能用它证明通用指令理解。本机只复现了分数高低的方向，两项都没精确对齐。
- SmolVLA 使用 LeRobot 发布的多任务策略，按其预处理器把 image 与 image2 依次映射为 camera1 与 camera2，加载配套的 [SmolVLM2](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct)。每次执行 10 步，起始种子 1000。以实际下载的检查点为准，不套用其他 revision 的分数。
- [Diffusion Policy](https://huggingface.co/iFaz/diffusion-libero_goal-seed3-15000) 是社区 15k 检查点。作者报告 Goal 十题各一局合计 0/10，评测批大小 4 大于每题局数 1，[当前版本参数检查](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/configs/default.py) 会拒绝。这里批大小改为 1，评测种子选 1000，保留原 DDPM 调度和每次执行 32 步。训练种子 3 与评测种子分开记录。这项只能算适配复测。
- [X-VLA](https://huggingface.co/lerobot/xvla-libero) 按 [LeRobot 评测文档](https://huggingface.co/docs/lerobot/xvla) 使用绝对控制、每局上限 800 步、种子 142、批大小 1、每题一局。使用原版专用状态转换、图像预处理和 [BART 分词器](https://huggingface.co/facebook/bart-large)。为控制显存占用分进程跑任务。与相对控制的默认预算有差异，不能直接排位。

四类方法共五份权重。统一使用 [LeRobot 0.4.4 评测入口](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/scripts/lerobot_eval.py)，双相机为外视和腕视，另有机器人本体状态。默认处理器使用末端位置、轴角和夹爪关节，输出端为七维动作。X-VLA 使用单独的 [旋转和动作转换](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/policies/xvla/processor_xvla.py)。这些方法的视觉定位由已训练策略内部实现，没有外接物体检测器或从仿真读出目标位姿。ACT 和 Diffusion 不接收语言指令。用单任务、非语言策略验证执行链路，用语言条件策略观察多任务能力。

**种子不等于初态编号。** [上游环境](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/envs/libero.py) 在 reset 时递增初态编号，提前终止还会调用一次 reset。两条轨迹一旦出现不同终止行为，后续同序号局就可能使用不同初态。CSV 中 episode 是各题局序，start_seed 是命令起始种子。每局成功取 eval_info.json 的 successes，核对 max_rewards 和 overall。不能把这些连续十局当成逐局配对。默认 Goal 300 步，Spatial 和 Object 280 步，LIBERO-10 为 520 步，原 Orbit 为 220 步。旧实验只作背景。

## 下一轮先解决什么

1. **先复核差异。** 在另一台 GPU 机器按相同版本与分组重跑，检查模型卡和本机结果不一致的 ACT 抽屉任务、两种 VLA 表现相反的长程任务。保留运行间差异。
2. **再增加初态。** 优先将 LIBERO-10 整套从每题一局扩到每题十局，提前固定任务清单、顺序与原生预算。用新目录，重新从首局开始，首轮只作探索记录，不把两次重复的首局相加。报告逐题分母、失败类型和控制步。
3. **最后再测 Orbit。** 在同一公开基线、同一输入权限和动作接口上，核验真实初态后做有无 Orbit 的配对。事先确定只改变哪个环节，同时记录任务成功数、延迟和动作预算。若性能变化无法归因，保留负结果。

## 在另一台 GPU 机器复测

以下是 Linux + CUDA 的迁移命令，工作目录为仓库的 `experiments/libero`，需 uv 和 Git。用全新目录，任一步失败就停。不要安装到原 Orbit 环境。实测平台是 Windows、RTX 5060 Ti、Python 3.11.18、CUDA 版 PyTorch 2.10.0、torchvision 0.25.0、GLFW。Linux EGL 和全新联网安装仍需独立验证。本机通过固定 revision 的 HTTPS 文件下载并校验，下面的 prepare 使用 Hub 客户端。模型及分词器的固定版本和摘要见 [external.py](external.py)。

~~~bash
set -eu
B="$PWD/.local/external"
mkdir -p "$B"
uv venv "$B/env" --python 3.11
source "$B/env/bin/activate"
export HF_HOME="$B/hf-cache" TORCH_HOME="$B/torch-cache"
export LIBERO_CONFIG_PATH="$B/config" MUJOCO_GL=egl
export NUMBA_CACHE_DIR="$B/numba" MPLCONFIGDIR="$B/mpl"
export HF_HUB_DISABLE_TELEMETRY=1 WANDB_MODE=disabled
uv pip install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu128
printf '%s\n' torch torchvision opencv-python opencv-python-headless rerun-sdk > "$B/excludes.txt"
uv pip install --link-mode copy --excludes "$B/excludes.txt" --target "$B/deps" \
  'lerobot[libero,smolvla]==0.4.4' hf-libero==0.1.5 robosuite==1.4.0 \
  gymnasium==1.4.0 gym==0.25.2 mujoco==3.3.0 numpy==1.26.4 numba==0.61.2 \
  pyarrow==21.0.0 transformers==4.57.6 diffusers==0.35.2 huggingface-hub==0.35.3 \
  'sympy>=1.13.3' networkx jinja2 'pillow>=10' h5py
uv pip install --target "$B/vision" --no-deps opencv-python==4.10.0.84
export PYTHONPATH="$B/deps:$B/vision"
python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name())"
git clone https://github.com/Lifelong-Robot-Learning/LIBERO.git "$B/libero-src"
git -C "$B/libero-src" checkout --detach 8f1084e3132a39270c3a13ebe37270a43ece2a01
python external_setup.py "$B/libero-src"
python -m unittest test_external
for key in 100k 20k smol diffusion xvla; do python external.py prepare "$key"; done
mkdir -p "$TORCH_HOME/hub/checkpoints"
P="$TORCH_HOME/hub/checkpoints/resnet18-f37072fd.pth"
curl -fL https://download.pytorch.org/models/resnet18-f37072fd.pth -o "$P"
echo "f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec  $P" | sha256sum -c -
export HF_HUB_OFFLINE=1
~~~

[准备脚本](external_setup.py) 复制原版资产，保留 hf-libero 的 BDDL 和初态，在依赖副本中关闭文件日志。Windows 还需从 mujoco 包所在目录加载 DLL 并避免强制 EGL，脚本已处理这两处。Windows 用环境内的 Scripts/python.exe、分号分隔 PYTHONPATH、MUJOCO_GL=glfw。本机使用兼容 NumPy 1.26 的 PyArrow 21 覆盖较新的版本。未修改 LeRobot 评测、任务、奖励或策略实现。派生配置只去掉不兼容的空 pretrained_revision，并把依赖模型名改成本地路径。

<details>
<summary>Windows PowerShell 准备命令</summary>

从仓库的 experiments/libero 目录在新会话执行。下面使用 PowerShell 7.3 以上和 uv，评测前保持同一会话。新建短路径可减少长路径问题。

~~~powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$B = Join-Path $PWD '.local/external'
New-Item -ItemType Directory -Path $B | Out-Null
uv venv "$B/env" --python 3.11
$py = "$B/env/Scripts/python.exe"
$env:TORCH_HOME = "$B/torch-cache"
$env:HF_HOME = "$B/hf-cache"
$env:LIBERO_CONFIG_PATH = "$B/config"
$env:NUMBA_CACHE_DIR = "$B/numba"
$env:MPLCONFIGDIR = "$B/mpl"
$env:MUJOCO_GL = 'glfw'
$env:PYTHONUTF8 = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:WANDB_MODE = 'disabled'
uv pip install --python $py --no-deps torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu128
'torch','torchvision','opencv-python','opencv-python-headless','rerun-sdk' | Set-Content "$B/excludes.txt" -Encoding ascii
uv pip install --python $py --link-mode copy --excludes "$B/excludes.txt" --target "$B/deps" 'lerobot[libero,smolvla]==0.4.4' hf-libero==0.1.5 robosuite==1.4.0 gymnasium==1.4.0 gym==0.25.2 mujoco==3.3.0 numpy==1.26.4 numba==0.61.2 pyarrow==21.0.0 transformers==4.57.6 diffusers==0.35.2 huggingface-hub==0.35.3 'sympy>=1.13.3' networkx jinja2 'pillow>=10' h5py
uv pip install --python $py --no-deps --target "$B/vision" opencv-python==4.10.0.84
$env:PYTHONPATH = "$B/deps;$B/vision"
& $py -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name())"
git clone https://github.com/Lifelong-Robot-Learning/LIBERO.git "$B/libero-src"
git -C "$B/libero-src" checkout --detach 8f1084e3132a39270c3a13ebe37270a43ece2a01
& $py external_setup.py "$B/libero-src"
& $py -m unittest test_external
foreach ($key in '100k','20k','smol','diffusion','xvla') { & $py external.py prepare $key }
New-Item -ItemType Directory -Path "$env:TORCH_HOME/hub/checkpoints" | Out-Null
$P = "$env:TORCH_HOME/hub/checkpoints/resnet18-f37072fd.pth"
curl.exe -fL https://download.pytorch.org/models/resnet18-f37072fd.pth -o $P
if ((Get-FileHash $P).Hash -ne 'f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec') { throw 'ResNet hash mismatch' }
$env:HF_HUB_OFFLINE = '1'
$R = "$B/runs"
~~~

下节的逐行评测命令将开头的 `python` 换成 `& $py`，跳过首行 Bash 变量定义。汇总用 `& $py external_report.py --frames` 后接所有正式输出目录，勿传入冒烟目录。不要将 Bash 换行符复制进 PowerShell。

</details>

### 评测

先运行到 smol10 可复核首批 36 局。运行到 xgoalb 合计 58 局。补齐 Goal 和 Spatial 为 83 局。加上 LIBERO-10 为 103 局，最后跑 Object，共 123 局。

~~~bash
R="$B/runs"
python external.py run 100k --episodes 1 --out "$R/pilot1"
python external.py run 100k --out "$R/act100"
python external.py run 20k --out "$R/act20"
python external.py run smol --suite libero_spatial --tasks 2 5 --episodes 3 --out "$R/spatial"
python external.py run smol --out "$R/smol10"
python external.py run xvla --suite libero_spatial --tasks 2 5 --episodes 1 --out "$R/xspatial"
python external.py run diffusion --tasks 0 1 2 3 4 5 6 7 8 9 --episodes 1 --out "$R/diffgoal"
python external.py run xvla --tasks 0 1 2 3 4 --episodes 1 --out "$R/xgoal"
python external.py run xvla --tasks 5 6 7 8 9 --episodes 1 --out "$R/xgoalb"
python external.py run smol --tasks 1 2 3 4 5 6 7 8 9 --episodes 1 --out "$R/smolgoalrest"
python external.py run smol --suite libero_spatial --tasks 0 1 3 4 6 7 8 9 --episodes 1 --out "$R/smolsprest"
python external.py run xvla --suite libero_spatial --tasks 0 1 3 4 --episodes 1 --out "$R/xspresta"
python external.py run xvla --suite libero_spatial --tasks 6 7 8 9 --episodes 1 --out "$R/xsprestb"
python external.py run smol --suite libero_10 --tasks 0 1 2 3 4 --episodes 1 --out "$R/smollonga"
python external.py run smol --suite libero_10 --tasks 5 6 7 8 9 --episodes 1 --out "$R/smollongb"
python external.py run xvla --suite libero_10 --tasks 0 1 2 3 4 --episodes 1 --out "$R/xlonga"
python external.py run xvla --suite libero_10 --tasks 5 6 7 8 9 --episodes 1 --out "$R/xlongb"
python external.py run smol --suite libero_object --tasks 0 1 2 3 4 --episodes 1 --out "$R/smolobja"
python external.py run smol --suite libero_object --tasks 5 6 7 8 9 --episodes 1 --out "$R/smolobjb"
python external.py run xvla --suite libero_object --tasks 0 1 2 3 4 --episodes 1 --out "$R/xobja"
python external.py run xvla --suite libero_object --tasks 5 6 7 8 9 --episodes 1 --out "$R/xobjb"
python external_report.py --frames "$R/act100" "$R/act20" "$R/spatial" "$R/smol10" \
  "$R/xspatial" "$R/diffgoal" "$R/xgoal" "$R/xgoalb" \
  "$R/smolgoalrest" "$R/smolsprest" "$R/xspresta" "$R/xsprestb" \
  "$R/smollonga" "$R/smollongb" "$R/xlonga" "$R/xlongb" \
  "$R/smolobja" "$R/smolobjb" "$R/xobja" "$R/xobjb" > "$B/reproduction.csv"
~~~

同一次调用使用的任务编号和分组也要保留。评测器每个进程设置一次随机种子，改变任务分组可能影响后续采样。显存紧张时减少单次创建的环境数，并记录分组差异。每次使用新目录。核对本地 manifest.json、local.log、eval_info.json 和视频。缺失权重、进程异常、缺局或重复局需单独记录，不能计作策略失败。不要上传原始日志、视频、权重或本地配置。对照 CSV 不包含路径。若不同机器结果不一致，先核对模型摘要、预处理、依赖版本、终止条件和实际初态，再讨论原因。
