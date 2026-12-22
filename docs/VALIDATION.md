# 怎样验证 ORBIT

**建议让 RUABench 承担主要的外部泛化评测，同时保留每次改动要跑的本地回归。** 先验证单臂适配和计时，再扩大任务范围。目前尚未接入 RUABench，也没有可报告的榜单分数。

## 合入前检查

Linux 下在仓库根目录激活 [仿真环境](../README.md#运行)。输出目录必须尚不存在。无需真实模型。

```bash
export MUJOCO_GL=egl
python -m unittest -v test_instance_lab test_task_plan test_transport
python -m unittest discover -v
python test_adapter.py
python trial.py baseline-01
```

| 检查 | 通过依据 | 无法据此推断的能力 |
|---|---|---|
| 快速集和完整发现 | 规划、传输、实例关联、关节控制等用例完整通过 | 任意布局成功率 |
| 模拟 HTTP | 拒绝非法回复，重新观察后重试并完成放置 | 真实模型准确率和延迟 |
| 六场景恢复 | 关闭重试时抓空即停，三色首次受扰后恢复，无干扰直接完成，再次受扰后停止 | 跨机器人迁移 |
| 修改操作台时 | 启动服务，核对页面和静态资源，再在浏览器验证操作 | 实际到位与承托稳定性 |

核对 `summary.json` 的 case、phase、err、misses、attempts，失败时检查各场景的 `audit.json`。四次放置和两次按约停止都符合预期。不要把四除以六当作策略成功率。

## 哪些问题交给 RUABench

[官方协议](https://ruabench.github.io/docs/evaluation-protocol.html) 覆盖 73 种任务配置和家庭、实验室、仓库三个场景。每场景选 5 个固定布局时，每个配置共 15 个布局。离线决策时暂停，在线按 0.125×、0.25×、1× 三档运行。可用同一模型对照推理延迟怎样影响动作。

| 试点任务 | 主要问题 | 与现有回归的差异 |
|---|---|---|
| [传送带包裹](https://ruabench.github.io/docs/pick-parcel.html) | 识别编号、取出目标、保留其他包裹 | 传送带上的目标会持续移动 |
| [转台找球](https://ruabench.github.io/docs/find-ball.html) | 揭开遮挡后及时复看、追踪、捕获 | 还要复原杯子，需分开记录失败步骤 |
| [套碗](https://ruabench.github.io/docs/stack-bowls.html) | 按尺寸排序、释放、等待稳定 | 无法替代双罐带载连续承托测试 |

## 先验证接入成本

1. 单独配置 [RUABench 环境](https://github.com/RLinf/RUABench#readme)。官方安装采用 Python 3.11、Isaac Sim 5.1.0、Isaac Lab v2.3.2，需要适配的 NVIDIA GPU、场景资产和原生扩展。保留 ORBIT 的 Python 3.12 与 MuJoCo 环境，避免共用依赖。
2. 先用 [官方模拟服务](https://ruabench.github.io/docs/policy-integration.html) 验证通信与动作尺寸。首选 Panda 单臂夹爪，默认控制频率 20 Hz，目标为 8 维。现有 YAM 关节数、相机标定、坐标系和夹爪单位均需核对。不得直接转发 YAM 关节命令。
3. ORBIT 走工具调用路线时参考 [RPent 适配器](https://github.com/RLinf/RUABench/tree/main/policy/agent/rpent)，用 PolicySpec 注册控制器命令。先做 dry-run，再连接一局。映射任务文本、带时间戳的观测、动作、技能回执和停止条件。评分真值仅供验收器使用。
4. 先跑一个固定布局，核验重放、动作安全限制和时钟。若适配器不能复现基础抓放，或实时档持续触发基础设施判废，先修执行链路，暂停扩大测试。

## 已完成的 CPU 预检

2026-12-22，使用独立的 Python 3.11 环境和 [RUABench 9c16f67](https://github.com/RLinf/RUABench/tree/9c16f6705de67b7158529cf4c1173cfdc70cc189)。只读取配置所需的公开资产，未把资产复制到 ORBIT。

- `ruabench list` 枚举出 73 项配置。在 warehouse 场景、种子 42 下，包裹、转台找球、套碗三项均通过官方 `--check-config` 检查，均能生成 RPent 的离线和实时控制器命令，共 6 组。
- 官方 π₀.₅ 模拟服务返回 `ruabench.pi05.v1`，包含 7 个 Panda 关节和以米计的夹爪宽度，频率 20 Hz。该检查只读取接口元数据。
- 预检使用官方参考策略。仍需编写 ORBIT 控制器适配，加载完整资产，在 GPU 上验证动作执行、时钟与评分。

在已配置依赖和场景资产的 RUABench 仓库根目录复核。以下命令不在 ORBIT 环境中执行。

```bash
set -e
python -m ruabench list
for task in C-TR-01 CUP-SEARCH-01 W-U02; do
  python -m ruabench run --task "$task" --scene warehouse --seed 42 --check-config
  for mode in offline realtime; do
    python -m ruabench eval agent rpent --task "$task" --scene warehouse \
      --seed 42 --mode "$mode" --output "runs/preview-$task-$mode" --dry-run
  done
done
```

## 建议的首轮对照

冻结代码、模型版本、工具、提示、布局、种子和预算。比较同一模型直接调用与增加 ORBIT 复核和恢复两种策略，保持可用观测和动作权限一致。先选仓库场景、上述 3 项任务、各 5 个布局，跑离线和实时两档，共 3 × 5 × 2 × 2 = 60 局。仅作可行性试验。扩大到多场景、多基模前，把调试和留出布局分开。

- 按任务和档位报告完成率、里程碑 Score，以及在线 AT-Score。附配对变化、模型调用数、延迟分布、恢复次数、误停和首次失败步骤。小样本列原始分子与分母。
- 按官方协议排除时钟或图像超限造成的基础设施无效局，另列无效数和原因。策略超时或动作被拒算普通失败。配对分析仅用双方有效的共同布局，同时公布各自有效率。
- 先让评审者复核成功、失败及高分未完成的回放，检查评分是否真正覆盖目标。试点通过后再扩大为主要外部评测。仅在符合官方完整协议时对比公开榜单。

[安装说明](https://ruabench.github.io/docs/installation.html) · [支持的机器人](https://ruabench.github.io/docs/embodiments.html) · [策略接口](https://ruabench.github.io/docs/policy-integration.html) · [研发排期](https://github.com/weichenrs/orbit-robot-use-public/issues/8)
