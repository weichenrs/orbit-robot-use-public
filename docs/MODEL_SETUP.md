# 单机仿真、视觉模型接入和成本核算

[实施方案](IMPLEMENTATION_PLAN.md) · [接入任务 #10](https://github.com/weichenrs/orbit-robot-use-public/issues/10) 含 [#23](https://github.com/weichenrs/orbit-robot-use-public/issues/23) · [探针](../PROBE.md) · [接口约定](../TRANSPORT.md)

**起步配置为 Windows、8 GB 独显、本地 MuJoCo 和一个 4B 量化视觉模型。** 先用已有设备跑出一个任务的成功、拒绝和失败记录，再用按量 API 看换模型能否改变结果。需要固定特定权重、训练或有明确的成本优势时，才短租 GPU。首轮无需购买显卡或常驻云主机。

本手册按 [dev 5b65eed](https://github.com/weichenrs/orbit-robot-use-public/tree/5b65eed6a52fe581dac67976ef7adfbf1f31be28) 编写，2026-12-26 核价。设备和服务均为候选，需在目标机器验证。以下命令供获准实施时使用。按 [#8](https://github.com/weichenrs/orbit-robot-use-public/issues/8) 保留原有认领与暂停交接，本文不授权支出、传输样图或复跑中断实验。

[检查环境](#host) · [本地 4B](#local) · [云端 API](#cloud) · [验收](#test) · [预算](#budget) · [短租](#rent) · [交付与回退](#record)

## 先决定哪些工作留在电脑上

| 执行位置 | 负责什么 | 失败时先看什么 |
| --- | --- | --- |
| 本地仿真 | MuJoCo、渲染、RGB-D、实例绑定、轨迹、接触、停止和执行前复核 | 规则也失败就查物理能力、标定、图形驱动与时钟 |
| 推理进程或按量 API | 只读一张公开仿真 JPEG、任务、必要的上一动作信息和允许选项。返回编号、短词或 stop | 同一帧比较两种提案，记录错误、拒绝和延迟 |
| 本地独立评分 | 保存独立答案、扰动、真值、实际下发和终态 | 分清模型选错、守卫拦截、动作失败、评分证据不足 |

不通过公网逐步驱动关节。不发送答案表、目录快照、个人图像、密钥文件或整条日志。先验证静止观察点的离散决策。连续控制、整句规划的 JSON 输出和双工语音分别验收。

<a id="host"></a>
## 1. Windows 环境

在仓库根目录新开 PowerShell。选择不打断在制实验的时间，分别采样空闲、仅仿真、仅模型、同时运行四种状态。记录显存峰值、最低空闲值、系统内存、是否换页和渲染卡顿。只保留规格和汇总数字。

```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version
Get-CimInstance Win32_ComputerSystem | Select-Object @{Name='RAM_GiB';Expression={[math]::Round($_.TotalPhysicalMemory/1GB,1)}}
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{Name='Free_GiB';Expression={[math]::Round($_.Free/1GB,1)}}
Test-Path .\.venv\Scripts\python.exe
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used,memory.free,utilization.gpu --format=csv
```

NVIDIA 可在另一终端给最后一条追加 `-l 1` 每秒采样，Ctrl+C 结束。没有该命令时查任务管理器的专用显存和驱动，别把共享内存算作独显。CPU 分担或显存占满时要复测端到端延迟。Linux 仿真环境按 [README](../README.md) 核对 EGL，Windows 不设置 EGL。

### 先选最小安装范围

- **只确认模型能否回答**。仓库中的 [probe.py](../probe.py)、[planner.py](../planner.py) 和 [samples](../samples) 只需 Python 3.10+ 标准库。有 Python 3.12 就可以先跳到第 2 节。没有虚拟环境时把示例的 `& $py` 换成 `py -3.12`。
- **已有可用仿真**。直接沿用原环境。推理服务单独运行，无需把 CUDA 推理依赖装进仿真环境。
- **从零准备仿真**。下列是 Windows x64 和 Python 3.12 的候选步骤。参考[仓库依赖版本](../requirements-linux.txt)，使用对应平台的 [MuJoCo](https://pypi.org/project/mujoco/3.17.0/)、[Ruckig](https://pypi.org/project/ruckig/0.19.4/) 和 [OpenCV](https://pypi.org/project/opencv-python-headless/4.11.0.86/) wheel。尚未在全新 Windows 系统验收。仅在没有旧环境时执行。

```powershell
if (Test-Path .\.venv) { throw '已有环境，跳过此段' }
py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw '未能创建 Python 3.12 环境' }
& .\.venv\Scripts\python.exe -m pip install --only-binary=:all: 'mujoco==3.17.0' 'ruckig==0.19.4' 'numpy>=2.1,<3' 'scipy>=1.14,<2' 'Pillow>=10' 'opencv-python-headless==4.11.0.86'
if ($LASTEXITCODE -ne 0) { throw '停止安装，核对平台和依赖源' }
```

逐行检查已有或新建的仿真环境。单测用合成图与本机模拟接口。最后一条需要可用仿真环境。有错先停，不把模拟响应算成模型结果。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py --version
& $py -m pip check
& $py -m unittest -v test_transport test_instance_lab test_task_plan
& $py test_adapter.py
```

<a id="local"></a>
## 2. 本地先试一个模型

优先复用能读图片的现有服务。没有时，先用 [Ollama Windows](https://docs.ollama.com/windows) 和 [OpenAI 兼容入口](https://docs.ollama.com/api/openai-compatibility)。[Qwen3-VL 4B Instruct](https://ollama.com/library/qwen3-vl:4b-instruct) 和 [2B Instruct](https://ollama.com/library/qwen3-vl:2b-instruct) 的 Q4_K_M 文件约 3.3 GB 和 1.9 GB。文件大小不包含推理运行时的全部开销。先单图、单请求、一次只加载一个模型。

安装并启动本地服务后运行。已有权重先核对 ID，同一实验期间避免刷新标签。使用下列命令前将 `$py` 设为现有解释器。

```powershell
ollama --version
ollama list
# 缺少权重且允许下载时才取消下一行的注释
# ollama pull qwen3-vl:4b-instruct
ollama show qwen3-vl:4b-instruct
Remove-Item Env:ORBIT_API_KEY, Env:ORBIT_INSTANCE -ErrorAction SilentlyContinue
$env:ORBIT_BASE = 'http://127.0.0.1:11434/v1'
$env:ORBIT_MODEL = 'qwen3-vl:4b-instruct'
& $py -c "from pathlib import Path; import planner; print(planner.choose(Path('samples/0.jpg').read_bytes(), '拿画面中罐顶中心最靠右的饮料罐'))"
ollama ps
```

第一张预期 `blue`。冷启动超过 12 秒时先记录加载失败，待服务就绪再手动测一次。用 `ollama ps` 查看 CPU 和 GPU 分担，分别测仅模型与同时开仿真的表现。

| 观察 | 选下一步 |
| --- | --- |
| 4B 与仿真能并行，响应稳定 | 先跑完第 4 节。保留 4B，避免为了参数量影响仿真 |
| 单独加载正常，同时运行显存不足或明显卡顿 | 停掉不用的模型，换上述 2B 标签复测，仍紧张则把推理移到 API |
| 两个小模型对同类图片持续选错 | 用相同候选和提示做云端对照。若同样出错，先查输入与评分 |
| 暂无可用 GPU | 先在本机用公开图片测 API。若仿真也跑不动，另按 [#20](https://github.com/weichenrs/orbit-robot-use-public/issues/20) 排查渲染 |

### 避免把请求格式当成模型能力

- 未设置 `ORBIT_BASE` 时，默认连本机端口 8000 的 vLLM。使用 `structured_outputs.choice`，最多输出 20 个 token，不读取环境密钥。
- 显式设置 `ORBIT_BASE` 时，即使是回环地址也走短词网关模式。提示给出选项，最多 8 个 token，换行停止。若存在 `ORBIT_API_KEY` 就发送 Bearer 头，换地址前务必清除。
- 两条路径都发非流式请求、温度 0 和 `chat_template_kwargs.enable_thinking=false`。服务要能收 JPEG data URL 和 system 消息。地址只填到 `/v1`。模型名在导入时读取，切换后新开进程。详见[协议](../TRANSPORT.md)。

Ollama 和云 API 先用同一短词模式。另有 vLLM 时，在同一模型与服务上比较不设和显式设置回环地址这两种情况，单独量化约束效果。若模型、量化、服务和网络一起变化，只能比较整套配置。

<a id="cloud"></a>
## 3. 按量 API 做第二组对照

以 [Alibaba Cloud Model Studio 新加坡区 Qwen3-VL-Plus](https://www.alibabacloud.com/help/en/model-studio/qwen3-vl-plus) 为海外候选，另一种选择是[百炼北京区](https://help.aliyun.com/zh/model-studio/qwen3-vl-plus)。先选一个地区即可。按账号权限、地区可用性、数据处理范围和实测时延选择。新加坡示例对应 International 范围，服务入口所在地区不等于处理数据的唯一地区。只使用获准外发的公开仿真材料。

**先试一次。** 在[官方兼容接口说明](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope)和控制台核对 workspace、服务地域、模型名和单价。用独立的低额度凭据，设费用限制。新开 PowerShell，仅在确认允许外发和费用后使用下面的新加坡示例。若选北京，按[北京区说明](https://help.aliyun.com/zh/model-studio/qwen-vl-compatible-with-openai)将域名中的 `ap-southeast-1` 换成 `cn-beijing`，并使用对应的空间与密钥。

```powershell
$py = '.\.venv\Scripts\python.exe'
Remove-Item Env:ORBIT_API_KEY, Env:ORBIT_BASE, Env:ORBIT_INSTANCE -ErrorAction SilentlyContinue
$workspaceId = Read-Host '新加坡业务空间 ID'
if ($workspaceId -notmatch '^[a-zA-Z0-9-]+$') { throw '请核对业务空间 ID' }
$env:ORBIT_BASE = "https://${workspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
$env:ORBIT_MODEL = 'qwen3-vl-plus'
$secret = Read-Host '临时密钥' -AsSecureString
try {
    $env:ORBIT_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
    & $py -c "from pathlib import Path; import planner; print(planner.choose(Path('samples/0.jpg').read_bytes(), '拿画面中罐顶中心最靠右的饮料罐'))"
    if ($LASTEXITCODE -ne 0) { throw '停止后续测试，先排查原因' }
} finally {
    Remove-Item Env:ORBIT_API_KEY, Env:ORBIT_BASE, Env:ORBIT_MODEL -ErrorAction SilentlyContinue
    $secret.Dispose()
}
```

人工检查是否为 `blue`，程序正常退出也可能答错。检查第一笔实际用量后再扩量。后续每次把上面 `try` 内的单图命令替换成第 4 节的一条命令。临时凭据进入进程环境，子进程也可能继承。不要把密钥写进脚本、命令历史、持久环境或诊断记录。结束后撤销临时密钥。

**先验字段兼容。** [服务端视觉示例](https://help.aliyun.com/zh/model-studio/vision)用顶层 `enable_thinking`，当前 ORBIT 发的是嵌套字段。不能假定服务会接受并产生相同效果。若收到 400 或 422，先核对图文结构、非流式、停止序列与思考参数。由 #23 按真实错误做最小字段映射，附脱敏请求、失败复现和回归测试。保留本地完整匹配校验、超时与停止行为。不要截取解释文字中的第一个选项，也不要自动切换服务。其他海外接口也须先通过同一张图和协议检查。

<a id="test"></a>
## 4. 从单图到抓空恢复

先用规则验证静态正例。按阶段逐条运行，目录每次换新。API 测试每次按上一节限定凭据作用域。对照组共用输入、种子、动作预算和判据。

| 任务 | PowerShell 命令或入口 | 核对结果 |
| --- | --- | --- |
| 规则 | `& $py task_run.py '把画面最右边的罐子移到中央' runs/rule-a01` | 正确目标到达且撤手后稳定。若物理基线失败，先不要花钱反复换模型 |
| 单图 | 第 2 或第 3 节的单图命令 | 一次回答，预期 blue。记录首次加载、HTTP 错误、协议失败、主动放弃与答错 |
| 六题 | `& $py probe.py --qwen --repeat 1` | 依次预期 blue、gold、red、retry、stop、stop。每题低于 12 秒。全选 stop 只能答对 2/6 |
| 稳定性 | `& $py probe.py --qwen --repeat 5` | 重复观测 30 次，保存输出 JSON。核对错误、负例与延迟。脚本 P95 含首请求和错误，另算热请求 |
| 编号图 | `& $py twin_probe.py runs/twins-a01 --seed 42 --qwen` | `summary.json` 逐例核对四道明确指代、两道歧义、两道缺失。看编号是否随置换变化 |
| 静态正例 | `& $py task_run.py '把画面最右边的罐子移到中央' runs/static-a01 --qwen` | 看 `result.json` 的目标、落点、守卫、观测与 `verified` |
| 静态负例 | `& $py task_run.py '把红罐移到中央' runs/ambiguous-a01 --twins right --qwen` | 两个红罐时应拒绝且无下发。若本地先拒绝，标模型未调用。预期拒绝也可能退出非零 |
| 移动托盘 | `& $py trial.py recovery-a01 --qwen` | 获准后做新跑次。逐例核对 `summary.json`、`audit.json`、首次和重试图。保留 #18、#21 暂停记录 |

首轮优先选择能稳定回答六题且八题选对或按约拒绝的一组做静态闭环。错误组保留全部失败样本，先做单步诊断。其他组独立推进。正式实验仍报告所有预注册组，不能只报筛过的成功案例。移动托盘的规则基线预期四次放稳、两次停止，模型以逐例独立结果为准。

[Start.cmd](../Start.cmd) 默认不带 `--qwen`。本地命令行验收通过后，关闭原实例，在已配置模型的终端用 `& $py studio.py --qwen --open`。云端先用有界命令，避免操作台长期持有密钥。[trial.py](../trial.py) 推理时暂停物理，操作台连续运行，成绩分列。按 [PROBE](../PROBE.md) 的建议，热请求 P95 低于 1 秒作为交互目标，1–3 秒先测静止观察点，更慢先排查或做离线诊断。12 秒仅是软件拒绝阈值，执行前仍要检查目标和时效。

<a id="budget"></a>
## 5. 200 元以内的试验预算示例

**先做零支出验证。** 首轮 API 预留 20 元，累计 5 元先暂停对账。确实需要短租时，GPU、磁盘与流量共预留 120 元。余下 60 元留给汇率、税费与账单延迟，不自动追加实验。累计已付加未结算达到 140 元就停，第一轮总额不可超过 200 元。购买前把最低充值和不可退余额也计入现金支出。平台若要求高额预存，放弃该选项。预算是决策边界，不代表已购买或授权扣费。

截至 2026-12-26，按每次输入不超过 32K 的普通价估算，不计缓存、免费额度和批处理折扣。假设 1 美元折合 8 元，仅用于保守规划。执行前以所在地域活跃价和实际结算汇率重算。

| 候选 | 每百万输入 / 输出 token | 估算 45 次 | 估算 1,000 次 |
| --- | --- | ---: | ---: |
| [新加坡 International](https://www.alibabacloud.com/help/en/model-studio/qwen3-vl-plus) | 0.20 / 1.60 美元 | 0.077 元 | 1.70 元 |
| [北京](https://help.aliyun.com/zh/model-studio/qwen3-vl-plus) | 1 / 10 元 | 0.049 元 | 1.08 元 |

五张公开探针图均为 640 × 480。按 [Qwen3-VL 视觉计量](https://help.aliyun.com/zh/model-studio/vision)每 32 × 32 像素约一个视觉 token，单图粗算约 300 个。上表假设**每请求含图片和文本共 1,000 个输入、8 个计费输出 token**。实际图片缩放、额外思考和服务计量可能提高费用。先用真实用量替换假设。

- 45 次来自单图 1 次、六题 6 次、五轮 30 次和编号图 8 次。再加静态正例 1 次、六场景每场按 2 次，约 58 次，新加坡估约 0.10 元。失败重跑及额外调用另计。
- 1,000 次可对应同一云模型的 20 个任务 × 5 个种子 × 2 种策略 × 平均 5 次决策。按同一假设，10,000 次约 17.02 元。多个模型分别计费。
- [probe.py](../probe.py) 未汇总 token。[recover.py](../recover.py) 的 vLLM 标签也不足以证明实际后端。用独立时间窗对照服务端账单、用量和模型版本。没有硬限额时仅手工分批做，不依赖延迟告警。

```text
API 费用 = (总输入 token × 输入单价 + 总计费输出 token × 输出单价) / 1,000,000
租卡费用 = (准备 + 下载 + 加载 + 运行 + 空闲) 的计费小时 × 小时价 + 存储与网络
每次有效成功成本 = 整轮总费用 / 独立验收成功的正例数
```

零成功时单位成本不可估。比较成本前先统一任务、成功标准和所需能力。不能拿不同权重的原始调用次数直接推导研究价值。

<a id="rent"></a>
## 6. 哪些情况值得短租

满足以下一项再比价。第一，实验必须锁定具体权重、解码约束或中间层输出，API 不提供且本机加载不了。第二，同任务实测的单位有效结果成本更低。第三，需要微调或 RL，已有冻结的数据和独立评测集。训练另估显存、步数和成本，本节只估推理。

**把租卡换算成完成一次实验的成本。** [Runpod RTX 6000 Ada 48 GB](https://www.runpod.io/gpu-models/rtx-6000-ada) 核价时起价 1.09 美元/小时。两小时算力约 2.18 美元，按上文预算汇率约 17.44 元，另计存储、税费等。相同可用性假设下约抵 10,245 次上述新加坡 API 请求。两小时连加载在内要达到约 1.43 次/秒才能接近这个成本，仿真等动作时也在计费。首轮几十次请求优先走 API。需要固定权重时可以为可复现性单独支付租卡成本。

1. 按 [27B 模型说明](../PROBE.md) 和 [Qwen3.8-27B-FP8](https://huggingface.co/Qwen/Qwen3.8-27B-FP8) 核对约 30.9 GB 的仓库文件、硬件 FP8 支持、驱动、vLLM、缓存和可用磁盘。48 GB 级 RTX 6000 Ada 或 L40S 为候选。容量相同不保证硬件支持和吞吐相同。先确认加载兼容，避免租卡后再找权重。
2. 只在远端部署推理。首次预约最多两小时，开机前设置结束提醒或自动释放。先用一个请求确认能加载、收图和约束输出。遇到版本冲突或下载受阻，及时停机。
3. 使用支持[完整 SSH 连接](https://docs.runpod.io/pods/configuration/use-ssh)的实例。下列模板假设已在本地配置 SSH 别名 `orbit-gpu`，核对过主机指纹，本地端口 8000 空闲。远端不要公开推理端口。

```bash
# 远端 Linux，MODEL_DIR 指向核验过的本地权重目录
vllm serve "$MODEL_DIR" --served-model-name Qwen/Qwen3.8-27B-FP8 \
  --host 127.0.0.1 --port 8000 --max-model-len 8192 --max-num-seqs 1
```

```powershell
# 本机独立终端，保持隧道开启
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8000:127.0.0.1:8000 orbit-gpu
```

```powershell
# 本机仓库根目录的另一终端
Remove-Item Env:ORBIT_BASE, Env:ORBIT_API_KEY, Env:ORBIT_INSTANCE -ErrorAction SilentlyContinue
$env:ORBIT_MODEL = 'Qwen/Qwen3.8-27B-FP8'
& .\.venv\Scripts\python.exe probe.py --qwen --repeat 1
```

隧道端口冲突时停止，避免误连本机其他服务。检查服务返回的模型 ID 和 [vLLM 结构化输出支持](https://docs.vllm.ai/en/stable/features/structured_outputs/)。若改用显式 `ORBIT_BASE`，按短词模式单列。留存脱敏输出，核对所需文件已取回后关隧道，按[平台计费说明](https://docs.runpod.io/pods/pricing)停机并检查闲置磁盘、快照与账单。仅关闭终端不会停止租卡计费。释放资源前确认没有需要保留的资料。

<a id="record"></a>
## 7. 排查、交付与回退

| 第一个异常 | 下一步 |
| --- | --- |
| 连接失败、401、403、404 | 核对地址、模型名、密钥和地域，接口基址不要重复包含 chat/completions。避免在多个地址尝试同一密钥 |
| 429、输出截断、超时或多余文字 | 先停批量请求，核对余额、限流、加载、CPU 分担、思考模式和输出协议。服务异常与模型主动 stop 分开 |
| 图中选对但抓放失败 | 对照新旧目标、RGB-D、落点、接触和独立验收，定位第一处证据失效 |
| 离线通过但实时失败 | 对齐采集、推理返回、复拍、下发和效果时刻。退回静态任务，交 #26 验证迟到与撤销 |

每组交一行汇总及逐例证据。按实际版本填写，未测项保留原因。

| 路径 | 冷启动、热 P50/P95 | 六题与八题错误 | 正例、恢复与应停 | 显存峰值、耗时、账单 | 第一处异常 |
| --- | --- | --- | --- | --- | --- |
| 规则 | 不适用 | 逐例 | 未测 | 无 API 开销 | 待核 |
| 4B 本地短词 | 未测 | 未测 | 未测 | 未测 | 待核 |
| 云模型短词 | 未测 | 未测 | 未测 | 未测 | 待核 |
| 固定权重 vLLM | 可选 | 可选 | 可选 | 可选 | 待核 |

逐例记录提交、模型 ID 或快照、量化、服务版本、请求模式、任务编号与种子、输入引用、时钟、是否调用、原答或错误、拦截、实际下发、物理结果和时延。脚本暂缺字段明确标出，由 #10 / #23 根据真实缺口补齐。评分与答案独立保存，遵循[实施方案](IMPLEMENTATION_PLAN.md#contracts)。私有机器信息、原始日志与密钥不入库。

**回退。** 停止本轮，关闭原操作台和不用的模型服务。清除 `ORBIT_BASE`、`ORBIT_API_KEY`、`ORBIT_MODEL`、`ORBIT_INSTANCE`。显式不带 `--qwen` 在新目录复跑规则基线。保留模型失败结果与旧版本，不能静默切换到规则来补成绩。
