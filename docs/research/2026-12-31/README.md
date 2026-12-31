# PodeRUA 在 ORBIT / LIBERO 上的复现评估

2026-12-31 · [十项进展与来源](RUA-2026-12-31.md) · [GroundedRUA 警报索引](GroundedRUA-move-alerts.csv) · [ORBIT 实验快照 #50][src] · [PodeRUA v1][paper] · [作者项目页][site]

**能独立实现论文的方法，先做抓碗子集。** 用 ORBIT 验证观测、动作和失败恢复流程无需训练。要让 2B 模型自己从图像写出这些多轮程序，需要重建训练样本并微调。现有公开材料不足以承诺复现全部分数。以下为文献、代码和已有逐局结果的核查，未训练模型或新增仿真成绩。

## 先看卡在哪一步

按 [PR #50](https://github.com/weichenrs/orbit-robot-use-public/pull/50) 的提交 `2c504f9` 核对。旧实验使用 Qwen3-VL-8B-Instruct，各阶段初态与工具不尽相同。下表只在各自条件内解释。

| 已有证据 | 下一步应检验的问题 |
|---|---|
| [首轮](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/baseline.csv)普通与复查均为 0/4。[接触记录](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/contacts.csv)的 1,760 个控制步中，9 步双指同时接触，全部来自 03 初态 1 普通组，闭爪指令下双指接触为 0 步。 | 先验证到达、闭爪和抬升能否按顺序发生。首轮数据不足以检验持物后的恢复收益。 |
| [A2 首帧](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/camera-order.csv)原双图 10/20，单主图 14/20，带用途标记的双图 15/20。06 的两个初态、四种输入合计 0/8，7 次点到同类干扰物。 | 06 先验证“选中哪只碗”。偏移回归很难纠正实例选择错误。A2 测的是首帧，不能据此删除接近后的腕部视图。 |
| [C 组](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/reference.csv)中 03 记忆组最近到物体刚体原点 35.0 mm，已提前合爪，无指垫接触。[E 组](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/grounded.csv)中 03 两组首点均对，相对位移组有 16 步单侧接触，四局均未闭爪。 | 分开记录选点、接近、合爪时序和抬升。刚体原点距离不等于接触误差。 |
| [外部基线](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/EXTERNAL.md)有 123 局正式评测。两种 VLA 在 LIBERO-10 的 15 个成功样本中，有 11 个在 220 步后完成。 | 保留作为环境和预算参照。不同策略、初态及动作频率的成功率不能直接相减。 |

## 哪些可复用，哪些要补

| 模块与代码 | 可沿用 | 改动及训练需求 |
|---|---|---|
| [环境和裁判](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libworld.py#L94-L144) | LIBERO `8f1084e`、Panda、初态重置与摘要、环境 done 和 check_success | 旧入口只接 Spatial 和 Goal，写死 220 步。四套评测另接 Object、LIBERO-10，LIBERO-PRO 扰动另装并锁版本、种子和预算。无需训练。 |
| [双摄与反投影](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libworld.py#L146-L165) | 两路 RGB、主图深度标定、毫米转换 | 两路虽开了深度，目前只保存主图深度和逆矩阵。新增腕部逐帧深度与外参。论文附录 A 为 448×448 像素，旧版为 384×384、坐标 0–1000。明确像素原点、翻转、主点、单位与取整，保留原版回放。无需训练。 |
| [动作参数](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libagent.py#L130-L132)和[控制循环](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libtest.py#L57-L82) | `point` 已能把模型给出的世界系毫米偏移加到可见表面点上，另有相对移动和夹爪控制 | 当前每次一条 JSON，最多 10 个 OSC 步、旋转增量为零。需支持到达或超时、独立开合、抬升、持物检查与条件退回。先用 OSC 验证流程，论文的限位 IK、可选偏航和姿态支持另验。执行器无需训练。 |
| [协议](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/protocols.py)与[请求日志](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libtest.py#L20-L56) | 同初态配对、模型响应、耗时、用量、逐控制步回执 | 新增跨轮变量、代码历史和状态反馈。用受限语法解析允许的赋值、原语及条件分支，限制步数与调用，勿直接执行任意模型代码。固定模板仅作工程对照。 |
| [动作复核](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libcheck.py#L13-L45)、[重放](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/libreplay.py#L15-L32)、[接触审计](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/contact_audit.py#L14-L46) | 保留独立复算、指垫接触、官方成功和离线判分的分工 | 旧检查含 383 像素上限、单段 10 步等假设，接触与掩膜诊断依赖第一个目标谓词为 On。新协议另加校验，抽屉等任务需另配诊断。真值禁止进入在线策略。 |
| [现有汇总](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/README.md)、[深度筛查](https://github.com/weichenrs/orbit-robot-use-public/blob/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/DEPTH.md) | 旧失败可挑诊断题。保留 GG-CNN2 作为独立对照 | 已公开的 CSV 没有完整图像、代码和接触标签。LeRobot 的成功统计也不能直接当监督样本。重新生成轨迹，勿将不同模型输出拼成示教。 |

### 关键差异有三处

1. **深度。** 论文 §3.1 在 9×9 窗内去掉超范围深度。若 P80−P20 大于 15 mm 就取 P20，否则用中位数。像素不移动。与 ORBIT 之前把点移向邻近高抓取分数位置的实验分开比较。没有有效深度时应显式报错，并记录此实现选择。
2. **偏移。** 训练时从仿真几何构造可见表面点与期望接触点。按实际相机投影、取整、取深度、反投影，检查边界和回投误差，必要时换相机。监督量是 `δ = 期望接触点 − 反投影表面点`。E 组额外提供的 `首点世界坐标 − 当前末端坐标` 表达的是剩余路程。接口能接收 δ 不代表模型学过 δ。
3. **动作时序。** 静态检查[项目页演示][site]中 3 个 LIBERO-PRO 样例的 9 个代码单元。三例均先用主图接近，再用腕图重定位，最后切回主图。第二轮均含移动、闭爪、抬升、持物检查和失败分支。抽屉例还涉及横竖姿态。样例说明接口需求，不能估算成功率。论文图 A1 的 12 cm 悬停、16 cm 抬升仅是取碗示例。

## 如何重建训练

[基座 RynnBrain1.1-2B](https://huggingface.co/Alibaba-DAMO-Academy/RynnBrain1.1-2B) 已公开。核查时，论文首页所指 [GitHub](https://github.com/OPTML-Group/PodeRUA) 与 [Hugging Face 集合](https://huggingface.co/collections/OPTML-Group/poderua) 均返回 404。没有可核验的官方 LoRA。作者项目页的 Training setup 补充了 LIBERO 4,759 局、RoboDojo 2,520 局，按基准分开训练。只做 LIBERO 可以先不做双臂和真机。

- **先生成教师轨迹。** 按交互类型编写程序生成器。用训练端的位姿、尺寸与任务关系算标签，写出带像素、偏移和原语的代码单元，送回仿真执行。保存每轮 RGB、相机标定、状态、历史、目标代码及损失掩码。只保留最终通过环境验收的示教，失败日志另存。测试时不使用任务专属生成器。
- **补恢复样本。** 论文 §4.3 在首次抓取闭爪前改变执行，保持原代码。先抬高 3 cm，沿横跨夹爪闭合轴的方向、角度扰动 ±30°，水平移 3.5–5.5 cm，再下降闭爪。检查实际抓空。让程序张开退回，重新观测、定位、抓取。保留受扰轮上下文，屏蔽该轮监督损失。闭爪开度阈值需在训练侧校准，在线 holding 与离线双指接触分开。
- **一次联合微调。** 同一 LIBERO LoRA 学习选点、偏移、相机使用、动作组合、历史引用和失败恢复。没有证据需要为每项单独训练网络。论文 §6.1 给出 rank 64、α 128、dropout 0.05、BF16、20 epochs、全局 batch 32、学习率 3×10⁻⁴、5% 预热后余弦衰减。无需从头预训练或先做强化学习。
- **先验功能再测速度。** 先用完整词表、常规精度、贪心解码。词表裁剪、8 位量化、模板与训练集 n-gram 推测解码可以延后。0.22 秒是作者在 RTX A6000 上批量 1 的单轮回放推理。不得当作端到端耗时。

剩余不确定项包括全任务模板和接触规则、各任务与恢复样本占比、训练与评测初态清单、可见性容差、开度阈值、控制终止条件、LoRA 注入层和完整提示模板。需逐项冻结自定值。主表给出的 LIBERO 90.2% 与 LIBERO-PRO 58.7% 是作者结果，后者只平均位置和任务两类扰动。偏移消融 30.08% → 11.58% 来自 RoboDojo，无法据此预报 LIBERO 的增益。

## 建议先做的最小验证

| 顺序 | 试验与约束 | 继续条件 |
|---|---|---|
| 1. 无训练，检查可执行性 | Spatial 03 做正常与注入抓空，06 做同类干扰。先在训练侧用几何教师按相同接口执行。校验双摄往返投影、指令到位、闭爪和抬升。 | 教师在多个初态重复通过环境验收，受扰样本中能确认抓空和后续重新抓取。若失败，先修正 TCP、相机和控制器。 |
| 2. 无训练，检查模型输入 | 冻结 RynnBrain1.1-2B，沿用 A2 和 E 的任务定义做开发诊断。先测定位，再用相同选点对比两种深度采样。把固定抓取模板与模型自主生成程序分组。 | 区分选错物体、无效深度、未闭爪、抓空、掉落、放置失败。无闭爪机会时，恢复能力记未触发。 |
| 3. 小规模 LoRA，再决定是否扩展 | 同一基座、相机、动作权限和预算，比较冻结与微调。再分别去掉偏移监督、等量替换恢复轨迹。训练、调参与留出初态隔离，禁止用 PRO 测试配置生成训练数据。 | 用上游完整成功率、配对救回和损失作主判断。另报动作、模型调用、端到端时间与受扰恢复分母。只在留出初态有稳定收益后扩到四套。 |

这三步分别检验执行能力、冻结模型表现和训练增益。几何教师和手写程序单列，不能算作模型自主成绩。ORBIT 旧版回归保留 220 步，正式对照各组统一采用该套件预先约定的物理预算。

## ORA 名称和版本

- [ORBIT 此前的实施方案 #45 第 206 行](https://github.com/weichenrs/orbit-robot-use-public/blob/b84a9d27a22f4b43a8775c61fc0c8a51d849bfc0/docs/IMPLEMENTATION_PLAN.md#L206) 引用 [Amazon FAR 的 Ora](https://github.com/amazon-far/Ora)，一个 9B 长上下文动作模型，GitHub 仓库 ID 为 1492252104。
- [fast-rua/ORA](https://github.com/fast-rua/ORA) 是 Open Robot-Use Agents，给现有模型提供工具和代码执行环境。[Hao AI Lab 的原博客](https://haoailab.com/blogs/ora/) 指向 [hao-ai-lab/ORA](https://github.com/hao-ai-lab/ORA)，新旧地址均解析为仓库 ID 1414978497。[WorldRUA](https://arxiv.org/abs/2612.38306) 参考文献 [81] 也指向该博客。其 [17] 是另一项 OpenRUA。
- [版本记录](https://github.com/fast-rua/ORA/blob/2ee349fb97bd1912406688f2f1c7f82e187f3e39/CHANGELOG.md) 显示 10 月预览版、11 月 v0.1.0 加入代码模式、12 月 30 日 v0.1.1 修复 RoboDojo 资产下载。ORBIT 的 YAM 适配来源 [making-rua-fast](https://github.com/fast-rua/making-rua-fast) 也单独维护。
- 若先验证零训练上限，可使用 [ORA v0.1.1](https://github.com/fast-rua/ORA/tree/v0.1.1) 比较同一模型的单工具调用与程序模式。其视觉工具、运动规划和预算需单独记录。换用 ORA 全套工具与更换 PodeRUA 模型是两个独立变量。

[paper]: https://arxiv.org/abs/2612.45377v1
[site]: https://chongyu-fan.netlify.app/posts/poderua/
[src]: https://github.com/weichenrs/orbit-robot-use-public/tree/2c504f9ecf53e212961d31957ed54218778c30ea/experiments/libero/
