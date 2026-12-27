# 在另一台机器上复测 Orbit · LIBERO

**先复现外部基线。** 从 [ACT、SmolVLA、Diffusion Policy 和 X-VLA](EXTERNAL.md) 开始，使用上游 LeRobot 评测器和公开权重。另见[公司端可复制指令](COMPANY.md)。

## 早期 Orbit 实验（暂缓扩展）

目标是比较同一视觉模型在相同初态和预算下，加入动作复查后能否完成更多原始任务。[当前结果和限制](RESULTS.md) · [配对汇总](baseline.csv) · [新初态定位诊断](first-frame.csv) · [独立检测与自由报点对照](PERCEPTION.md) · [十题相机实验与动作回执](FOLLOWUP.md) · [深度抓取筛查](DEPTH.md)

低预算跨模型复测建议先做四图预检和 [A2 相机对照](FOLLOWUP.md)，合计每模型 81 次请求。再加 E 的完整闭环对照，总上限为 169 次。仅需项目基础依赖，检测器和深度模型均为独立选项。

先做四图预检与首帧定位，再决定是否跑完整配对。全程只控制公开 Panda 仿真。服务必须接受 OpenAI 兼容的 Chat Completions、PNG data URL、多张图片与 JSON 对象输出。无需部署机器人硬件。

## 1　获取代码和环境

新目录执行以下命令。若已有本地工作，先 git fetch origin，在独立 worktree 检出该分支。无需等待其他 PR 合并。

~~~sh
git clone --branch experiment/libero-vlm-transfer --single-branch https://github.com/weichenrs/orbit-robot-use-public.git orbit-libero
cd orbit-libero/experiments/libero
git clone https://github.com/Lifelong-Robot-Learning/LIBERO.git LIBERO-8f1084e3132a39270c3a13ebe37270a43ece2a01
git -C LIBERO-8f1084e3132a39270c3a13ebe37270a43ece2a01 switch --detach 8f1084e3132a39270c3a13ebe37270a43ece2a01
~~~

已有该版本时，可跳过后两行，令 LIBERO_ROOT 指向该提交的仓库根目录。只用环境资源和固定初态，不用下载示范或训练权重。保持上游工作树干净。程序使用本地路径导入，上游版本需自行通过 git rev-parse HEAD 核对。

Windows PowerShell 使用短路径和 Python 3.11。以下命令不修改系统执行策略。Windows 适配在首次运行时只调整该目录下专用 .venv 内 robosuite 1.4.0 的 MuJoCo DLL 引用、GLFW 后端和临时日志设置，不改任务或判分。已实测 Windows。若使用 uv，建议加 --link-mode copy。

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe libworld.py
~~~

Linux 示例使用 EGL，需要可用的图形设备及驱动。此平台尚未实测。后续 Python 命令均应在专用环境中运行，Windows 未激活时用 .\.venv\Scripts\python.exe 代替 python。

~~~sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python libworld.py
~~~

libworld.py 只测试本地环境。确认输出包含任务文本和 50 个初态，连续两次重置的哈希相同。不要使用 python -O，配对审计会用到断言。

## 2　接入一个模型

通过环境变量提供机器自己的设置。无默认云端地址，不会自动切换供应商。ORBIT_BASE_URL 填到版本前缀，程序追加 /chat/completions。仅回环地址允许 HTTP。需要认证时用安全方式注入 ORBIT_API_KEY，代码不读取 .env。不要把密钥、内部地址、私有图像或网关响应提交到公开仓库。

| 服务 | --profile | ORBIT_MODEL 示例 | 请求差异 |
|---|---|---|---|
| [千问 3.8 原生视觉模型](https://help.aliyun.com/zh/model-studio/qwen3-8-27b/) | qwen | qwen3.8-27b | 百炼兼容模式，enable_thinking=false |
| [DeepSeek Flash 多图](https://api-docs.deepseek.com/guides/vision/) | deepseek | deepseek-flash | thinking.type=disabled。服务别名可能更新，记录实际部署版本 |
| 自托管千问 | vllm | Qwen/Qwen3.8-27B 或实际服务名 | chat_template_kwargs.enable_thinking=false，服务需启用视觉和多图 |
| 兼容网关 | generic | 实际模型名 | 不发送供应商扩展。网关侧关闭长思考以免截断 |
| llama.cpp | llama | qwen3-vl-8b-instruct | 本地基线使用 seed 42，关闭提示缓存，动作有 JSON 结构约束 |

如使用公司网关，请先核对可用模型名、视觉路由和数据权限。以下为本机已有 OpenAI 兼容服务的配置示例。模型服务单独启动，仿真无需持有权重。替换两个值和命令中的 profile 即可比较不同模型。每个模型使用不同的输出目录。

~~~powershell
$env:ORBIT_BASE_URL = "http://127.0.0.1:8000/v1"
$env:ORBIT_MODEL = "Qwen/Qwen3.8-27B"
~~~

~~~sh
export ORBIT_BASE_URL=http://127.0.0.1:8000/v1
export ORBIT_MODEL=Qwen/Qwen3.8-27B
~~~

## 3　按成本分阶段验证

以下每条带 --profile 的命令都会调用已配置的服务，可能收费。probe 只发四张随机顺序的纯色图片，单独执行只需 Pillow。其余调用会发送公开仿真 RGB、英文任务和机器人反馈。禁止转发公司私有材料。没有重试或自动降级，失败局保留原目录。重新跑用新名字，避免覆盖和挑选成功局。

~~~sh
python libtest.py probe --profile vllm
python libtest.py ground --profile vllm --out runs/q38-ground
python ground.py runs/q38-ground
python libtest.py pilot --profile vllm --out runs/q38-pilot
python libtest.py pairs --profile vllm --out runs/q38-pairs
~~~

| 命令 | 请求上限 | 读什么结果 |
|---|---:|---|
| probe | 1 | 四图颜色与顺序。通过仅代表这次响应正确 |
| ground | 8 | 4 个开发初态分别直接选动作和只定位。随后执行 ground.py 离线判分，查看 score.csv |
| pilot | 6 | 第 3 题初态 49，普通与复查各最多三次动作。检查动作、回执和两组初始图 |
| pairs | 176 | 第 3、6 题，各两个配对初态。每局最多 22 次决策、220 个控制步。查看 pairs.csv |

云端名称和内网名称可能不同。DeepSeek 例如设置 ORBIT_MODEL 为 deepseek-flash，配置经批准的地址后运行以下命令。无需在仓库写入配置。服务端必须实际支持四图输入。

~~~sh
python libtest.py probe --profile deepseek
python libtest.py ground --profile deepseek --out runs/ds-ground
python ground.py runs/ds-ground
~~~

## 4　复核

~~~sh
python libcheck.py runs/q38-pairs
python libreplay.py runs/q38-pairs
python libmetrics.py runs/q38-pairs
~~~

libcheck 对比代码摘要、决策请求、初态、RGB 和深度，并复算动作。请在产出记录的同一提交上运行。libreplay 不调用模型，重放已下发的控制步，逐帧比对并离线渲染实例掩膜。跨 GPU 或版本像素不一致时会停止，需标注未复核。libmetrics 输出 diagnostics.csv。判分程序可读实例掩膜，在线控制程序没有这个输入。未返回 usage 时令牌栏留空。

目标指标是同模型 Orbit 减普通组的配对成功率差，另报救回和损失数、首次分歧、实际调用与重复指令。记录服务版本、量化、模板、采样和日期；不同提供商的令牌量、模板与 JSON 约束不能直接对比。正式结论还需要提前冻结的未见初态和更多样本。

## 本机基线服务示例

使用 [Qwen 官方 GGUF](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF/tree/f982a07559d4a2f6c8744d840bf6fccab30eea96) 和 llama.cpp b13569，以下文件名从模型目录解析。服务保持运行，在第二个终端设置回环地址 http://127.0.0.1:18519/v1 和同名 alias，并使用 --profile llama。此命令专用于 8B 本机复现。

~~~sh
llama-server -m Qwen3VL-8B-Instruct-Q4_K_M.gguf --mmproj mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf --host 127.0.0.1 --port 18519 --alias qwen3-vl-8b-instruct --n-gpu-layers 99 --ctx-size 5376 --parallel 1 --device Vulkan0 --mmproj-device Vulkan0 --reasoning off --batch-size 256 --ubatch-size 128 --cache-type-k q4_0 --cache-type-v q4_0 --flash-attn on --image-min-tokens 1024
~~~

本实验目录只提交代码、说明和经检查的汇总。完整模型回复、原始图像、深度、工作目录与历史运行留在本机。
