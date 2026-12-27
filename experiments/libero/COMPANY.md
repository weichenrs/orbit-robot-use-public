# 公司端复测指令

以下整段可以直接交给另一台机器上的 Codex。先在已有模型服务上做低成本检查，得到许可后再运行可能计费的测试。安装细节、接口参数和完整命令见 [README](README.md)，已知失败见 [RESULTS](RESULTS.md)。

## 复制给 Codex

~~~text
请在当前机器上复测公开 ORBIT 的 LIBERO 视觉操作实验。仅使用公开仿真，不连接真实设备，不接入业务数据。

1. 仓库为 https://github.com/weichenrs/orbit-robot-use-public.git ，开发分支 experiment/libero-vlm-transfer，关联 PR #50。先检查现有仓库、origin、当前分支、工作区和项目约定。保留所有已有工作。在全新目录克隆该分支，或从刚 fetch 的远程分支新建独立 worktree，不重置现有目录。记录 git rev-parse HEAD。阅读 experiments/libero 的 README.md、RESULTS.md 与 COMPANY.md。当前实验不依赖其他未合并 PR。

2. 依照 README 准备独立的 Python 3.11 环境和指定提交的原版 LIBERO。核验上游 SHA 与干净状态。执行 python -m unittest -v 和 python libworld.py，验证同一初态可重复加载。首次只需仿真资源，无须下载示范数据。不要更改任务、物理、初态或判定函数。

3. 优先使用已获准的 Qwen3.8-27B 视觉部署，其次是 DeepSeek V4.1 Flash。核对服务实际部署名、多图输入、JSON 输出与模型版本。使用现有授权的环境变量或凭据管理器提供 ORBIT_BASE_URL、ORBIT_MODEL 和可选的 ORBIT_API_KEY，绝不回显密钥。遵循本机数据与费用权限；缺少模型权限时先完成环境检查，不擅自改用公网服务或其他模型。只发公开模拟器的允许观测。

4. 每个模型单独运行。先 probe 验证四张图片和顺序，再 ground 并用 ground.py 在离线环境核对结果，然后 pilot 验证动作和回执。如果网关丢图、输出截断或初态不一致，记录故障，不要当成模型任务失败。若接口正常且有调用预算，再跑 pairs，运行 libcheck.py、libreplay.py、libmetrics.py。每次用新的输出目录，保留失败和中断。初始实验每模型最多 191 次请求，没获授权不要调用收费接口。

5. 保持原始英文指令、相同的视觉输入权限、相机、动作空间、调用预算和采样配置。每局清空上下文。不要提供目标像素、物体位姿、实例分割标签、裁判、专家动作、任务解法或自动重抓。标注仅供模型运行结束后的离线复核。

6. 对每个模型分别汇报首帧可用坐标数与命中数、两组各自官方成功数/分母、配对成功率差、救回与损失、首次动作分歧、无效输出、令牌和耗时。说明跑过和未跑的部分。比对已有 8B 基线，明确模型间接口差异。只在同模型的普通组和复查组之间计算 Orbit 增益。保留失败，不按结果选择样本。

7. 如果还想判断失败是否源自视觉定位，且有额外调用预算，按同目录 PERCEPTION.md 在 8 个新初态上对照自由报点与候选选择。先确认 GPU 检测器工作，再发 16 次请求。可选再发 8 次，隐藏类别名，保留原框和编号。另报候选中心覆盖、两组各自命中、由错转对和由对转错，不把定位计入任务成功。含两项的总上限为每模型 215 次。

8. 在本机生成脱敏汇总和复现说明，未获单独授权不要外发或推送。若允许提交，另建分支和草稿 PR，绝不覆盖实验来源分支。不要上传地址、凭据、内部服务名、原始响应、日志、图像或模型文件。禁止自动合并。
~~~

## 快速运行清单

下面假定已进入 experiments/libero、激活专用环境并完成服务配置。示例针对自托管千问。百炼使用 qwen，DeepSeek 使用 deepseek，通用兼容网关使用 generic。切换服务时同时换输出目录前缀和模型配置，避免混用。不要用 python -O。

~~~sh
python -m unittest -v
python libworld.py
python libtest.py probe --profile vllm
python libtest.py ground --profile vllm --out runs/q38-ground
python ground.py runs/q38-ground
python libtest.py pilot --profile vllm --out runs/q38-pilot
python libtest.py pairs --profile vllm --out runs/q38-pairs
python libcheck.py runs/q38-pairs
python libreplay.py runs/q38-pairs
python libmetrics.py runs/q38-pairs
~~~

| 阶段 | 每模型请求上限 | 判断依据 |
|---|---:|---|
| 四图检查 | 1 | 顺序与颜色一致，仅说明该请求通过 |
| 初态定位 | 8 | score.csv，按模式各 4 次，保留无效坐标 |
| 短程联调 | 6 | 两组各最多 3 步，不计入正式结果 |
| 配对闭环 | 176 | pairs.csv，原环境判分，每组 4 局 |
| 离线重放 | 0 | replay.csv 和 diagnostics.csv，单独注明是否一致 |

可选的[独立感知对照与命令](PERCEPTION.md)另外需要 16 次请求，只用首帧。主实验每模型上限 191 次，启用此项后为 207 次，再做隐藏类别的对照共 215 次。

## 可带回的结果模板

保留公开模型名、版本日期、量化、代码提交、上游提交和运行条件。内部路由仅在本机核对。

| 模型与版本 | 动作首点命中 / 4 | 单独定位命中 / 4 | 普通成功 / 4 | Orbit 成功 / 4 | 救回 / 损失 | 差值（百分点） | 重放核对 |
|---|---:|---:|---:|---:|---:|---:|---|
| 待填 | 未跑 | 未跑 | 未跑 | 未跑 | 未跑 | 未跑 | 未跑 |

救回指同一初态普通组失败而复查组成功，损失则相反。完整四对时，百分点差为 100 ×（救回数 − 损失数）/ 4。未配对或服务失败应注明缺失原因和有效分母，不与完整四对合报。

| 可选感知实验 | 可选中心覆盖 / 8 | 自由报点命中 / 8 | 候选命中 / 8 | 隐藏类别命中 / 8 | 由错转对 / 由对转错 | 同类误选数（自由 / 候选） |
|---|---:|---:|---:|---:|---:|---:|
| 待填 | 未跑 | 未跑 | 未跑 | 未跑 | 未跑 | 未跑 |
