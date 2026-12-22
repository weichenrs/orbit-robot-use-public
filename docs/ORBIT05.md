# ORBIT 05 · 从技能执行到任务验收

2026-12-20 ｜ 设计评审与基线实验 ｜ 起点 [ORBIT 04 / 8908400](https://github.com/weichenrs/orbit-robot-use-public/tree/feat/observe-active-views)

## 决策

先回答一个问题。抓取工具执行结束后，系统凭什么决定可以开始搬运？在同一个模型、执行器和预算下，比较只返回动作状态与返回可核验证据的效果。首次迭代保留 04 的运动控制、接触检测、独立物理评测与静态实例跟踪。新增的比较入口已实现。下文 05.1–05.4 是待开发计划。

## 第一轮结果

[完整逐场景摘要](observe05-baseline.json) · Linux、Python 3.12.16、MuJoCo 3.17.0、EGL。A/B 六对初始 RGB 的 SHA-256 全部相同。两个规则组各跑六轮，不做统计外推。

| 场景 | A 固定视角 | B 规则补看 | C 千问 |
| --- | --- | --- | --- |
| 正常 | 0.87 mm | 0.87 mm | 待测 |
| 初始遮挡 | 停止，任务失败 | 补看 155°，0.82 mm | 待测 |
| 被推开 | 0.85 mm | 0.85 mm | 待测 |
| 瞄准误差 | 0.83 mm | 0.83 mm | 待测 |
| 平躺 | 拒抓 | 拒抓 | 待测 |
| 工作区外 | 拒抓 | 拒抓 | 待测 |

正例 3/4 对 4/4，负例均 2/2，干扰恢复均 2/2。B 的抓取决策用图从 8 增加到 13。增加的五张里，一张使遮挡任务成功，另外四张出现在负例。倒罐有姿态异常证据，缺失则可能仍有遮挡。下一轮分别测试何时继续补看、何时停止。C 未找到本地服务，退出码 2，没有模型成绩。基线未覆盖误导性接触和放置失败，零误报不说明模型已经可靠。

## 复现本轮三组对照

在工程根目录使用已有的 Python 3.12 仿真环境。Windows 安装有项目依赖的 .venv 后双击 Compare05.cmd，控制台显示新结果目录。若只有新下载的源码，可在 PowerShell 创建隔离环境。下方安装命令使用项目的依赖列表，文件名沿用原名，Windows 轮子兼容性需在目标机验证。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-linux.txt
.\Compare05.cmd
```

| 组 | 抓取决策 | 复核 | 要回答的问题 |
| --- | --- | --- | --- |
| A | 规则，只用 215° | 04 视觉规则与独立物理验收 | 信息不足时固定视角怎样失败 |
| B | 规则，按 215°、155°、180° 依次补看 | 同 A | 增加可用视角能解决多少问题 |
| C | 本地视觉模型，选择 pick、未用视角或 stop | 模型另选 finish/stop，保留 04 视觉与物理验收 | 整套模型策略相对 B 的代价与增益 |

A 的限制只作用于每次抓取前，三组均允许抓空后退回，同一抓取最多重试一次。三组使用相同六套固定夹具、执行器、8000 个控制拍上限和物理评分。推理期间冻结仿真。B 与 C 同时改变选视角和末端声明，不能把差异全部归因于主动观察。后续在相同已缓存的放置帧上替换末端判断，再固定末端判断只替换抓取策略。

### 本机模型要求

- 需要已启动的图片聊天服务，支持 GET /v1/models 与 POST /v1/chat/completions、数据 URL 图片、单选纯文本返回。默认仅检查 127.0.0.1 的 8000、1234、11434 端口，找唯一含 qwen 的模型 ID。多实例时显式指定服务和精确 ID。此入口不使用外部地址、不转发环境密钥，不安装或启动模型。模型名由服务声明，无法证明具体权重。
- 默认运行 A/B，显式 --qwen 增加 C，Windows 入口默认含 --qwen。只重跑 C 用下方最后一行。各次使用新目录。只跑 C 时没有跨组首帧对照。
- 六次图文预检检查最右罐、重试和缺失。保留答错记录，避免按正确率筛选模型。所有请求无有效答复则不启动 C。遵循 planner.py 的 12 秒超时设置与单选校验，部分服务不支持模板选项，先看 probe.json。若服务未加载视觉模块或只返回固定答案，预检和人工抽查同样重要。同一服务请先核验本地部署配置。

```bash
python compare05.py runs/rules
python compare05.py runs/three --qwen
python compare05.py runs/model --only-c --port 8000 --model "Qwen/Qwen3.8-27B-FP8"
python -m unittest test_compare05
```

summary.json 每轮刷新。positive 为可完成正例，refusal 为倒罐与缺失的正确停止，recovery_cases 为两种扰动子集，均列出 [通过数, 分母]。views 只计决策用图。p95_ms 统计已计时的决策调用，规则和模型处理范围不同，模型含执行后的模型核验，未计时的异常及预检不在内。它不能代表实时端到端延迟。每轮 audit.json 保留原图索引、接触和物理记录。首张 RGB 哈希只检查初始画面一致性，不等于轨迹完全相同。返回码 0 表示完整运行且无系统错误，任务仍可能失败。1 为运行错误，2 为请求了模型但不可用，3 为首帧对照不一致。异常退出需查看控制台及进度文件。

## 源码分析

以下链接固定到本轮读取的提交。结论来自静态代码阅读，未本地复现外部机器人项目。Skydive 部分是第三方实验适配层，不涉及 OpenAI 的内部实现。

### 1. Thea · 执行器返回后，谁有权确认成功

[Context](https://github.com/EIT-HAI/Thea/blob/2c473375a62e4f8d420e155430047a99bf2e65d1/harness/context/state.py#L52-L76) 按生命周期区分常驻信息、刷新场景和累积历史。最近图片单独传递，压缩的是历史前缀。[TaskNotes](https://github.com/EIT-HAI/Thea/blob/2c473375a62e4f8d420e155430047a99bf2e65d1/harness/memory/task_notes.py#L104-L133) 区分经过评价器确认的成功与失败后恢复。ORBIT 可把工具定义和视角表常驻，把当前实例、证据年龄和夹持状态覆盖刷新，只追加动作摘要。不要把整段过期画面重新塞回提示词。

[执行管线](https://github.com/EIT-HAI/Thea/blob/2c473375a62e4f8d420e155430047a99bf2e65d1/harness/runtime/execution.py#L220-L279) 在工具完成后组织评价，再发布最终结果。[评价合约](https://github.com/EIT-HAI/Thea/blob/2c473375a62e4f8d420e155430047a99bf2e65d1/harness/evaluation/contract.py#L118-L154) 用工具名读取后置条件，重新采样。外层 success 说明评价调用完成，内层 evaluation.status 才说明动作效果。[分段执行](https://github.com/EIT-HAI/Thea/blob/2c473375a62e4f8d420e155430047a99bf2e65d1/harness/runtime/action_segments.py#L82-L149) 只在 process 时有界继续。process 是仍在进行，不能等价为证据不足。ORBIT 另外保留 unknown，并优先用接触、几何和当前图像判断。禁止用同一个模型的自评代替物理评分。

### 2. ORA · 让执行结果决定下一步是否合法

[交互状态机](https://github.com/fast-rua/ORA/blob/ccd1801ebec262ad5764af163519c14260c943a4/ora/orchestrator/episode/interaction.py#L177-L201) 将“未写入的拒绝”与“可能改变了世界”分开。前者可以不消耗机器人动作预算，但仍要求重新观察。执行失联时可显式进入世界状态未知。[回执核算](https://github.com/fast-rua/ORA/blob/ccd1801ebec262ad5764af163519c14260c943a4/ora/orchestrator/episode/receipt_accounting.py#L9-L44) 分开统计调用、拒绝和实际执行，关联 observation_id 与 receipt_id。[主循环](https://github.com/fast-rua/ORA/blob/ccd1801ebec262ad5764af163519c14260c943a4/ora/orchestrator/episode/loop.py#L535-L553) 分开限制墙钟、机器人决策和模型请求，并在重置时核对种子。

[技能分段](https://github.com/fast-rua/ORA/blob/ccd1801ebec262ad5764af163519c14260c943a4/ora/orchestrator/episode/action_executor.py#L328-L368) 先保存执行证据，再检查环境是否已经结束，最后分类阶段结果。中止不能误算成未到达。ORBIT 应给“明确拒绝”“结果未知”“动作未到达”不同的错误码。若执行后连接断开，先按动作 ID 查询和补看，绝不因超时直接重复夹爪动作。

### 3. FastRUA · 可以提前想，必须有条件地执行

[常驻动作队列](https://github.com/fast-rua/making-rua-fast/blob/1162e7deb6f377b42fee837567d9fdea63e5defd/robot/kernel.py#L650-L721) 串行启动动作，错误和停止清空后继项。replace_from 在锁内检查总容量后替换待执行后缀。这个机制不能发现“函数正常返回但物体没抓住”。因此 ORBIT 的下一步提案除依赖动作 ID，还要依赖已满足的后置条件。早期只缓存一个提案，保留同步回退。先以日志回放验证过期、取消及重置，后做并行。

### 4. 三个 Skydive 相关项目

- **Roboparty/skydive-RUA** 的 [执行前检查](https://github.com/Roboparty/skydive-RUA/blob/31199fc2e7154d96ed7731cc0c96e826104120c1/rua/policy.py#L314-L342) 丢弃过期或局部目标变化的动作。[执行反馈](https://github.com/Roboparty/skydive-RUA/blob/31199fc2e7154d96ed7731cc0c96e826104120c1/rua/policy.py#L393-L427) 要求父动作匹配、完成、未撤销且终点确认，才保留预测动作。[会话](https://github.com/Roboparty/skydive-RUA/blob/31199fc2e7154d96ed7731cc0c96e826104120c1/rua/skydive.py#L181-L197) 按命令 ID 去重。这些条件比单纯提高视频帧率更适合先迁移。
- **PyRUA-Lean / Skydive** 的 [parse_calls](https://github.com/DAGroup-PKU/PyRUA-Lean/blob/80838c818d8cadf0ca5f4cd409378ab053e77a33/src/pyrualean/skydive/runtime.py#L59-L99) 默认一条，允许配置到四条，先解析整段、检查方法名和参数签名，全部通过才执行。ORBIT 可先让模型返回有限枚举的工具调用。若以后支持短程序，整段预检查后逐步复核，不执行自由 Python。
- **SkyRUA** 的 [Franka 服务](https://github.com/HexaFuture/SkyRUA/blob/9001bffa68fed6a77edb6bc1f160d4d0c47912e9/skyrua/real/franka/service.py#L241-L267) 把预览与执行分开，检查最新计划、取消代次、有效期及起始关节漂移。可迁移的原则是“从已验证状态开始执行”。具体阈值不跨本体照搬。05 只做仿真和日志回放。
- [案例目录快照](https://github.com/LambdaHumanoid/Awesome-skydive-robotics/blob/188df0c597b607d9d3f648539a31cb9d9d6f2521/README.md) 当时显示 245 个项目与演示，包含同类项目与非开源展示，不用它统计性能。

**对公开评测的复算。** 从 [episodes.csv](https://github.com/Roboparty/skydive-RUA/blob/31199fc2e7154d96ed7731cc0c96e826104120c1/docs/robodojo/episodes.csv) 按 run 分组，共 24 行。Skydive JSON 2/6 通过、按钮 1/6，另两组 DeepSeek 各 0/6。JSON 组 133 次决策、124 个执行动作，77 次预测中 71 次执行。结合[作者记录](https://github.com/Roboparty/skydive-RUA/blob/31199fc2e7154d96ed7731cc0c96e826104120c1/docs/robodojo/README.md)，四次未过线时已提前发 done，其中剪刀 99.831 mm，门槛 100 mm。不能把“抬起”当作“达标”，也不能凭六个布局断言 JSON 一定优于按钮。这个失败动机应转成独立的临界验收集。


## 04 的具体改造点

| 现有位置 | 现在的行为 | 05 的最小改动 |
| --- | --- | --- |
| [observe04.py](../observe04.py) inspect / choose | 所有罐都必须可抓，模型只看当次画面和抓空提示，允许 pick 或补看 | 先保留原门禁。新增同一观测下的目标级判定影子日志，区分目标不可抓与旁边的罐倒了。确认碰撞与占用检查完整后才讨论放宽 |
| [recover.py](../recover.py) empty / tick | 抓空退回后重新观察，抓取完成自动提交 place | 在 take 结束、place 提交前插入 held 判定。第一版只记录若由新策略决策会怎样，不改变物理动作 |
| [instance_monitor.py](../instance_monitor.py) monitor | 已分离 visible 和 inferred，部分逻辑依赖中文阶段文本 | 复用可见与推算的区别，生成稳定的枚举阶段与时间戳。不可见不清空历史身份，也不把上一次位置当作当前测量 |
| [task_run.py](../task_run.py) Task.advance | 静态流程有规划、复拍、物理及视觉验证 | 与移动流程共享回执类型，先不统一两个执行器。保留独立的 score_body |
| [track.py](../track.py) verdict / [observe04.py](../observe04.py) verify | 物理评分与模型声明分开，末端物理判定先完成 | 模型输入管道不读取 done、真实位姿、夹具标签、期望答案及审计结果。评分器在旁路汇总 |
| [planner.py](../planner.py) choose_option | 约束单选并拒绝无效输出 | 第一版仍用单选。每个请求绑定观测编号和任务代次，过期答复只入日志。重置、取消和目标切换都使旧提案失效 |

### 05.1 · 先做可回放的技能回执

建议新增 receipts.py、replay05.py。独立记录 observation、proposal、dispatch、receipt、verdict、grade 六类事件。动作 ID 唯一，重放只消费记录，不重发动作。时间同时记录仿真拍与单调墙钟。示例为设计样例，不是测量结果。

```json
{
  "episode": "demo-1", "generation": 3, "observation_id": "o17",
  "action_id": "a8", "skill": "grasp", "target": "can-2",
  "execution": "completed", "effect": "unknown",
  "evidence": [
    {"kind": "bilateral_contact", "source": "measured", "tick": 620},
    {"kind": "target_held", "source": "inferred", "tick": 620}
  ],
  "reason": "target_occluded", "allowed_next": ["inspect", "hold", "stop"]
}
```

建议把 execution 设为 rejected、running、completed、aborted、unknown。effect 设为 satisfied、violated、unknown。执行结果未知时先核对设备状态，不能直接重试。模型 finish 只是声明。仿真验收取独立 grade，真实部署只记录可观测结果和人工复核，不能假定有仿真真值。

**验收**：把当前审计文件中能重建的字段转换为回执，缺失项标未知。回放相同输入两次产生一致判断。注入取消后迟到答复、相同动作重复回执、旧目标实例、接触信号过期，四种情况都不能下发后续动作。移除评分字段后策略输出必须不变。

### 05.2 · 在抬升与搬运之间增加一个决策点

先运行影子判断，再在仿真中启用。加入抬升时滑落、接触尚在但视觉短暂遮挡、抓到错误实例、旁边罐倒下、松爪后滚出等场景。不能把无关物体倒下直接等同于目标倒下。给长时失联设置停止条件，补看有预算上限。先使用现有模拟技能，不让模型直接给出关节速度或自由代码。

| 观测 | 允许的决策 | 独立验证 |
| --- | --- | --- |
| 双指无接触，已完成闭合 | 退回、重新定位或停止 | 不得空手搬运 |
| 双指接触，目标短时不可见 | 保持、补看或停止 | 不能把推算标成看见，也不重复闭合 |
| 末端状态未知或旧观测失效 | 核对、重观测、停止 | 旧提案执行次数为零 |
| 物体已出夹爪且落点可测 | 核对落点，再决定结束或纠偏 | 9.9、10.0、10.1 mm 三个边界回放，按原来的严格小于 10 mm 判断 |

### 05.3 · 把模型贡献从规则中分离

固定同一个模型、相同图片、工具、解码设置和预算。先比较自然语言结果与表达相同事实的结构化结果，再逐项开放补看与短程序。保留规则基线。每项按布局种子配对，先用 3 个种子排错，再选未见布局做独立验收。所有时间、失败、错误拒绝、被本地守卫拦截的错误继续提案都保留。按正例完成数、错误继续次数/不应继续的决策点、漏报与误报、恢复数/可恢复失败数、每任务调用与端到端耗时比较。对照中禁止用旧轨迹直接估计新动作成功率。

跨环境优先选 RoboDojo 单物体抬升，另用 RoboCasa 的一次取放验证。只复用执行状态、证据协议和策略，保持每个环境自己的成功条件。以 RoboDojo 抬高 100 mm 为例，应同时保留 initial、peak、final 和模型首次请求完成的时刻。进入下一阶段前要求未见场景的错误继续或误报减少，其他正例没有明显退化，否则保留简单规则。

### 05.4 · 最后再测异步

先在录制轨迹模拟 0、250、500、1000 ms 延迟，检查旧动作丢弃率。再开放最多一个等待提案，同时满足同任务代次、同父动作、目标未漂移、证据新鲜、前置条件确认才可执行。过期撤销只能触发重观测。实时实验要让物理时钟继续，报告从采集、请求、首个可用响应到执行的整条延迟分布。离线冻结实验单列，不能混算。
