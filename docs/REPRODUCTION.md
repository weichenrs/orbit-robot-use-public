# 从已有工作复现一次自主操作

[首页](../README.md) · [控制接口](CONTROL.md) · [实验设计](PLAN.md)

目前核对到的论文和开源实现各自覆盖部分链路。尚未找到统一 Windows Skydive、智元 G2 和同模型工具调用的通用评测协议。每条路线沿用原任务、原判定和原版本，逐项记录改动。

## 先跑哪一局

选 [SuperServo 固定版本](https://github.com/JIAjindou/SuperServo/tree/db589ce23d7b03b8a51cc3a49e7e085cb3441b8e) 的 Panda Carry。原项目提供可核对的参考轨迹和可交互的新局，适合排查 Windows 界面、执行器与代理三个环节。以下为待执行步骤。需 Git、Python 3.11、Tk、可用桌面和单独可用的 Skydive 代理。

~~~powershell
git clone https://github.com/JIAjindou/SuperServo.git
Set-Location SuperServo
git switch --detach db589ce23d7b03b8a51cc3a49e7e085cb3441b8e
py -3.11 -m venv .venv-panda
.\.venv-panda\Scripts\python.exe verify.py
.\.venv-panda\Scripts\python.exe -m pip install -r panda/requirements.txt
.\.venv-panda\Scripts\python.exe panda/sensors/run.py carry
.\.venv-panda\Scripts\python.exe panda/sensors/run.py carry --ui
~~~

| 环节 | 应观察到什么 | 最多能说明什么 |
|---|---|---|
| `verify.py` | 上游档案检查通过 | 文件及已记录的统计可以核对 |
| `carry` | 参考计划运行。作者给出的参考值为仿真 2.750 秒、放置误差约 1.47 mm | 控制器能否复现既定动作 |
| `carry --ui` | 打开新的 ROUTE 交互试验 | 界面可用。此命令不会代为启动 Skydive |
| 另行接入 Skydive | 仅交付原任务、窗口与公开操作说明。不给参考计划、日志、终端或答案。记录首个新动作、执行反馈、下一轮决策与最终评分 | 本次新闭环在该任务和预算下的表现 |

用 [记录模板](RUN.md) 留下首局。没有可用代理时停在界面检查。若主要想看逐轴点动与抓取，可用 [skydive-GUI 的 Panda 仿真](https://github.com/gulucaptain/skydive-GUI/blob/5fe8a495d20258a462dc6dce63c3575e86280185/docs/guide.zh-CN.md) 熟悉操作。两种界面动作粒度不同，不能混计。

## 论文实际改变了什么

| 一手来源 | 方法和证据 | 对复现的影响 |
|---|---|---|
| [SuperServo 预印本 §4](https://arxiv.org/html/2612.28275v1) · [实现](https://github.com/JIAjindou/SuperServo/tree/db589ce23d7b03b8a51cc3a49e7e085cb3441b8e) | 对比逐轴点动与可修订的定时三维路点。500 Hz 是本地伺服频率。输送带和慢速升降门分别用 0.25×、0.08×。 | 端到端对比同时改了接口和控制。记录物理速度、相机频率和实际推理时延，视频播放速度单列。 |
| [DexSkydive 预印本表 1](https://arxiv.org/html/2612.30130v1) · [代码与权重](https://github.com/gulucaptain/DexSkydive) | 作者报告转笔时直接画曲线为 0/20，语义命令结合学习到的运动模型为 20/20。后者使用曲线模型、残差策略和仿真预演。 | 50 Hz 属于执行回路。必须记录下层训练能力，区分随机命令耐久测试与实时代理测试。 |

以上数字均来自作者。下面两组才有本地离线复算，均未新调用 Skydive。

## 两组可复核的公开记录

### Skydive × RoboDojo

[固定快照与操作指南](https://github.com/by-luckk/skydive-robot-harness/tree/ecf475a40a99ffee8c6e2edd2f0bc834ea6732bb)。上游以 Mac 桌面展示头部和双腕 RGB、本体状态，工具可用标定和桌高。命令间物理暂停，墙钟继续。固定 seed 0、layout 0。

在该提交的仓库根目录用 Bash、Python 3.9+ 运行 `./reproduce`。此前按上游报告程序核对了 43 个输入的哈希及生成的 `RESULTS.md`。历史共有 21 个完整回合，十项任务首次通过 2 项，最近完整复测通过 7 项，后者为 735/1000 分、236 次提交、991.519 秒。期间工具和提示发生变化，部分回合共用上下文。**7/10 不代表首试通过率。**

| 上游命令 | 用途 |
|---|---|
| `./reproduce replay all` | 在新仿真中执行记录的运动请求 |
| `./reproduce desktop push_T` | 对新渲染的画面使用旧命令 |
| `./reproduce live general_pickup` | 新代理决策，需要上游指定的 worker、Mac 和代理权限 |

### RoboParty · X5 抓取

[固定快照与逐局数据](https://github.com/Roboparty/skydive-RUA/tree/31199fc2e7154d96ed7731cc0c96e826104120c1/docs/robodojo)。在该提交仓库根目录运行 `python docs/robodojo/summary.py`。四种配置共 24 局、675 条有效决策。Skydive 使用 WebRTC 持续视频，物理在推理时继续，执行端做 IK 和插值。

| Skydive 组 | 成功 | 有效决策 | 决策耗时 P50 / P90 | 源帧至动作 P50 / P90 |
|---|---:|---:|---:|---:|
| 按钮 | 1/6 | 140/156 | 672 / 1,047 ms | 约 1,200 / 1,582 ms |
| JSON | 2/6 | 133/136 | 688 / 965 ms | 约 1,272 / 1,488 ms |

JSON 组只有 124 次可匹配到执行。作者记录的四次失败都在达到 100 mm 前发出结束命令，其中一次只差 0.17 mm。这给出了“模型自报成功”和“裁判成功”要分开记录的具体理由。每个布局每组只测一次，按钮先跑，提示和传输条件也可能不同。不能据此断言 JSON 更优，或宣称已复现 Windows 桌面控制。

## RUABench 什么时候用

[RUABench W-U07 Hang Mug](https://ruabench.github.io/docs/hang-mug.html) 可直接作为动态任务候选。原评分区分抬杯、套上移动挂钩并释放、脱离夹爪支撑后仍悬挂，对应 15、70、100 分。优先保留原任务与阶段分，先核对原策略接入和仿真时钟。

当问题变成“推理期间目标移动，上一帧判断是否过时”时再开这组实验。固定同一策略，分开记录暂停、降速和持续物理，报告仿真秒 / 墙钟秒、帧龄与命令生效延迟。独立于 [G2 挂杯树](G2.md) 报告。
