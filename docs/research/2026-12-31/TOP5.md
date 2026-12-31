# ORBIT 复现与尝试优先级 · 2026-12-31

[首位任务 #52](https://github.com/weichenrs/orbit-robot-use-public/issues/52) · [PodeRUA 与 ORBIT 逐项对照](README.md) · [首批十项调研](RUA-2026-12-31.md)

**先用 MiniSkydive 验证运行中的改派，再用 ORA 和 PodeRUA 拆解抓取失败。** 本轮按 ORBIT 的实时交互目标、现有 LIBERO 实验证据、公开材料完整度、第一次有效对照的成本排序。不同任务的作者分数不跨榜比较。

## Top 5

| 顺序 | 复现对象 | 第一项实验 | 继续投入的判断 |
|---|---|---|---|
| 1 · P0 首位 | [MiniSkydive](https://arxiv.org/abs/2612.35593) 与 [Skydive-Arena E4](https://github.com/MiG-NJU/MiniSkydive/tree/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/robot) | 原版 L1 检查夹取，L3 检查听到临时改派后能否等指令、换箱、恢复原规则。无需训练。 | 有效触发改派后，优先比较有无动作后复查。若 L1 抓不起来，先拆分输入延迟、按键持续时间与落点。 |
| 2 | [FastRUA ORA](https://arxiv.org/abs/2612.45193) · [v0.1.1](https://github.com/fast-rua/ORA/tree/v0.1.1) | 用同一基模、相机、测量和运动工具比较单次工具调用与短程序。原版先跑 LIBERO-Pro Task / Swap。 | 同物理预算下，查程序能否减少漏闭爪、重复调用并提高完成率。基准和工具权限对齐后再迁移到 ORBIT。 |
| 3 | [PodeRUA](https://arxiv.org/abs/2612.45377v1) · [项目页](https://chongyu-fan.netlify.app/posts/poderua/) | 在 Spatial 03 用几何教师打通主图接近、腕图重定位、闭爪抬升和注入抓空后的重试。06 另测同类目标识别。 | 教师能重复完成后，再训练 [RynnBrain1.1-2B](https://huggingface.co/Alibaba-DAMO-Academy/RynnBrain1.1-2B) 的小规模 LoRA。先验证偏移监督与恢复数据的独立作用，暂缓全量复现。 |
| 4 | [OmniRUA](https://arxiv.org/abs/2612.45239) · [代码](https://github.com/boss-server-ops/OmniRUA) · [9B 权重](https://huggingface.co/heart666888/OmniRUA-9B) | 在 LIBERO-Live 分别测静态、口头改令和物体突移。输入固定后，分开统计察觉、停止、重定向与最终成功。 | 提高监控频率若只提高召回，先修操作策略。该项最适合检验桌面 E4 中的发现能否延伸到动作接口。 |
| 5 | [η₀-RL](https://arxiv.org/abs/2612.45317) · [OpenETA-RL](https://github.com/OpenMOSS/OpenETA-RL) · [27B 权重](https://huggingface.co/OpenMOSS-Team/ETA-RL-27B) | 直接用已发布权重，在原框架中与 Qwen3.8-27B 对照。先跑少量 LIBERO 留出初态，保留无效动作和失败明细。 | 若已能稳定抓取，再测相同基模加 ORBIT 复查后的配对收益。首轮无需自建强化学习训练集群。 |

### 这个顺序解决什么问题

- **先让任务产生可诊断的失败。** [ORBIT #50](https://github.com/weichenrs/orbit-robot-use-public/pull/50) 的首轮 8 局中，没有一次在闭爪指令下采到双指同时接触。用这批样本评估抓住以后的记忆和滑落恢复，很难分辨机制好坏。先把可直接运行的 ORA 用作外部参照，再承担 PodeRUA 数据重建成本。ORA 官方表里同一 DeepSeek 在 800 个 LIBERO-Pro 样例的代码模式为 87.5%，工具模式为 85.4%，仅差 2.1 个百分点。不能把所有提升都归给生成代码。
- **别把检测和补救混在一起。** OmniRUA 论文表 13 的 Unseen-8 三种子实验中，9B 的突移召回率从 2 Hz 的 71.4% 到 20 Hz 的 90.0%，但任务成功率从 12.5% 到 8.3%。分母随实际触发变化，样本很小。此处采用论文表 13 的 8 任务版本，仓库首页还有 4 任务的早期数字。已运行 [CPU 核对脚本](https://github.com/boss-server-ops/OmniRUA/blob/cb43400bf938d34acb2618f5d073d2b76a95fef6/experiments/verify_paper_numbers.py)，10 组公开 JSON 断言通过。脚本未覆盖表 13，不能据此声称复现闭环。
- **能用已训练模型就先做对照。** η₀-RL 和 [η₀](https://arxiv.org/abs/2612.40976) 是不同训练路线。前者用纯仿真可验证奖励强化学习，作者报告原版 LIBERO 87.0%、未见的 LIBERO-Pro 82.2%。若已有 MidRobo 环境，可用其原版评测作为中训练参照。两套系统的原始成绩无法分离训练和接口的影响。

## MiniSkydive 重点核查

MiniSkydive 是南京大学 MiG 团队发布的独立开源桌面代理，使用现有视觉语言模型。Skydive-Arena 是可单独运行的测试环境。选择页面上的 Agent 只会切换玩家记录，仍需独立启动代理。Windows 和 Linux 应用处于预览阶段，浏览器任务可在本地运行。

**最值得借的是动作后复查。** 论文 §3 的同一模型共享上下文，先发短动作，看到动作后的画面再核验。画面与声音在执行期间持续更新。新指令打断时，[运行时代码](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L1328-L1345) 将实际完成的命令写回历史。对 ORBIT，可以保留“已经抓住”，同时让“原计划投 A 箱”失效，并在本件完成后恢复原规则。

| 论文表 9，满分 1,000 | E4 分拣 | 13 项平均 |
|---|---:|---:|
| MiniSkydive 完整系统 | 456 | 453.0 |
| 去掉动作后推理 | 25 | 396.8 |
| 去掉共享上下文 | 139 | 267.7 |
| 去掉滚动记忆和检索 | 131 | 280.8 |
| 去掉流式感知与执行的解耦 | 189 | 368.7 |
| 去掉快模式 | 438 | 394.7 |
| 同基模 Baseline CUA | 246 | 342.8 |
| 闭源 Skydive | 311 | 814.7 |

E4 的单项领先无法推及整套。作者主测使用 DeepSeek-V4.1-Flash，附录 C 中本地 Qwen3.5-35B-A3B 的全套平均仅从 27.8 到 34.0。单项消融用于挑选验证方向，未给出足够的重复试验来估计各机制的稳定效应。

### 本轮已核验的内容

上游固定提交 [b7c2c19](https://github.com/MiG-NJU/MiniSkydive/tree/b7c2c19481b74910b5afabc13981b1d23b92ba17)。Linux，Python 3.12.14，Node 24.22.3，Chromium 156。未调用在线模型或控制真机。

- 运行 [runtime/watch 测试](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/tests/test_runtime_and_watch.py) 和记忆历史测试，38 项通过。包含动作后新帧、取消后不自动恢复、动态任务中断及历史保留等模拟测试。出现 1 条 Starlette 测试客户端依赖弃用警告。
- 浏览器策略阻止 file URL。采用上游支持的本机 HTTP 方式，Playwright 仅放行本机静态资源，使用系统 Chromium 跑 [check.py 的检查逻辑](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/check.py)。13 项导航、切换语言、E4 计时渲染和空格闭爪检查通过。该检查用 1366×768，只验环境。另用英文 1280×800 单独跑完一次无输入的 L1，导出 JSON 含一条 robot-report，0 分且未判无效。此为无人操作的负对照。
- [compare.py](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/robot/compare.py) 先在 Python MuJoCo 3.3.7 生成脚本控制，再用 Node 回放到网页同款 WASM 引擎。以下 7 组的计分、通过状态、逐件结果、检查项与抬升记录一致。脚本能读取物体位置和事件，不能作为看屏代理基线。

| 脚本条件 | 放对件数 | 得分 |
|---|---:|---:|
| seed 7，L1 至 L5 正常执行 | 3/3、4/4、5/5、6/6、7/7 | 各 1,000 |
| seed 11，L2 故意错箱 | 0/4 | 0 |
| seed 11，L3 忽略改派 | 4/5 | 683，未通过 |

**下一次有模型的实验。** 用隔离桌面，仅提供实时音频和屏幕，限制代理只能经键鼠输入。先确认浏览器播放的语音确实传到了代理，禁止读 DOM、脚本、物体真值和预录语音文件。L1 与 L3 可单独调试。正式比较另开英文 1280×800 五级连续局，固定版本和种子，切后台无效。按[上游判分](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/robot/simulation.js#L303-L334)，分开记录放对、等待、改派、恢复、闪光优先和剩余时间。L3 起还需全部改派正确。未触发改派时注明原因，保留该局总分。

## 同期工作如何安排

- **随首次成功抓取立即加入。** [When Should Robot-Use Agents Forget?](https://arxiv.org/abs/2612.41181) 表 1B 在 Fast-RUA 4B-RL 的 131 条前缀上，清除旧对话对已滑脱组提高 44.3 个百分点，对仍持稳组降低 42.0 个百分点。论文工具仓库核查时返回 404。先借用“持稳或滑脱 × 保留或清理历史”的配对设计，与 [GroundedRUA](https://arxiv.org/abs/2612.41331) 联用。清理计划和清空全部对话应分开测试。
- **执行和延迟。** [Robo-Pi](https://github.com/HenryLiu0405/robo-pi) 的后台控制器、[NanoSkydive](https://github.com/TianyuCodings/NanoSkydive) 的最小循环、[SuperServo](https://github.com/JIAjindou/SuperServo) 的 Panda Carry 适合排查接口。[JevBot](https://arxiv.org/abs/2612.38446)、[LazyRUA](https://arxiv.org/abs/2612.42814) 等出现稳定成功轨迹后再测延迟和调用次数。[ForceDuplex](https://arxiv.org/abs/2612.36391) 还要考虑力传感条件。
- **模型与训练。** [MidRobo](https://github.com/HumyuShi/MidRobo)、[Fast-RUA](https://github.com/roboterax/Fast-RUA) 可作训练参照。Fast-RUA 的动作数据可借鉴格式，需检查是否与留出扰动重叠。[GoodRUA](https://arxiv.org/abs/2612.44628) 和 [RUA-R1](https://arxiv.org/abs/2612.41437) 留到确定训练方向后。[DM1-Flash](https://huggingface.co/Dexmal/DM1-Flash) 和 [Amazon Ora](https://github.com/amazon-far/Ora) 主要用于比较动作策略。小米 XR-2 等可运行权重与评测入口。
- **长程经验。** [WorldRUA](https://arxiv.org/abs/2612.38306)、[RUA-RSI](https://arxiv.org/abs/2612.43061)、[Obs2Act](https://arxiv.org/abs/2612.40783) 待能重复完成单次抓放再评测跨局收益。[RUA-Arena](https://arxiv.org/abs/2612.37516) 的练习、冻结、迁移分离原则现在即可采用。

本轮补查使用[机器人代理论文索引](https://github.com/whq-pku1/Awesome-Robot-Use-Agent)和[项目索引](https://github.com/kairunwen/Awesome-Robot-Use-Agent)发现候选，再回查入选工作的原文与发布材料。清单覆盖当前决策所需的代表性路线，不主张穷尽所有新工作。
