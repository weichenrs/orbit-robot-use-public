# 在公开轨迹上复核多任务完成与保持

[返回研究方案](../docs/PLAN.md) · [分组结果](data/summary.csv) · [发生越界的片段](data/losses.csv) · [全部事件](data/events.csv) · [奖励对齐](data/alignment.csv)

**这两套公开记录没有显示“四项曾完成却在最后失效”是常见问题。** D4RL Kitchen 中四项都曾达标的 19 段，在末尾也都同时达标。值得继续研究的是较短序列中已有目标的失效，以及记录是否足以证明完成后的保持。robomimic Can Paired 中 100 条成功示范从第一次达标到记录结束只有 5 或 6 个观测。

这是对外部已有仿真示范的只读评测。没有混入 ORBIT 自建场景，没有重跑或训练策略。所有分数描述这些轨迹的可见证据，不能用作 ORBIT 的任务成功率或补救增益。

## 先看一个反例

在仓库根目录先执行 `cd audit`，随后在该目录运行，Python 3.12 标准库即可。无需下载原始数据、GPU 或仿真器。

```bash
python -S public_audit.py data/events.csv --episode partial 601
python -S public_audit.py data/events.csv --episode can 1
python -S public_audit.py data/events.csv rescored
python -S -m unittest -q test_public_audit
```

片段和段内观测从 0 编号。第一条命令还会显示同一运动在 Mixed 中的另一个标注。第二条会显示同初态的另一条 Can 轨迹。

|Partial 601 的段内位置|实际观测|
|---:|---|
|43|水壶首次进入目标范围|
|69|水壶离开目标，此后 164 个观测都未再进入|
|175|灯开关达标，水壶仍在目标外|
|217|滑柜达标，水壶仍在目标外|
|232|最后一次观测中灯和滑柜达标|

这段有 3 项曾达标，末尾只有 2 项。对应 Mixed 582 的第四个目标换成了下方炉头，在位置 130 达标。水壶在其他目标达标前就已失效，无法据此归因于后续操作。另一个案例 Partial 466 的微波炉状态在阈值附近反复切换，最长连续越界只有 5 个观测。持续时间能帮助区分这两类现象。

## D4RL Franka Kitchen v0

使用 Farama [官方文件注册](https://github.com/Farama-Foundation/D4RL/blob/89141a689b0353b0dac3da5cba60da4b1b16254d/d4rl/kitchen/__init__.py)和[目标定义](https://github.com/Farama-Foundation/D4RL/blob/89141a689b0353b0dac3da5cba60da4b1b16254d/d4rl/kitchen/kitchen_envs.py)。全量读取三个 HDF5，按 `terminals | timeouts` 切段，包含标志所在行。仅用可见状态，不外推最后一次动作后的未知状态。每项用原定义中的坐标子集计算欧氏距离，严格小于 0.3 计为达标。该阈值针对各自状态向量，不能解释为统一的米数。

|分组|片段|至少两项曾达标|四项曾达标 / 末帧同时达标|任一已达目标随后离开|连续缺失 ≥10 个观测|末尾仍有缺失|
|---|---:|---:|---:|---:|---:|---:|
|Complete|19|19|19 / 19|0|0|0|
|Partial|613|526|19 / 19|29|8|3|
|Mixed|613|578|0 / 0|33|10|6|

- **三份文件复用了运动。** 对每段的 30 维状态序列和动作序列计算联合摘要，排除目标向量和奖励。Partial 与 Mixed 的 613 段逐一匹配，Complete 的 19 段全部包含在 Partial 中。因此不能将三者当作独立样本，也不应用 Complete 做相对 Partial 的独立留出测试。
- **目标交接。** 当至少一项已达标，另一项首次达标时记一次交接，同一时刻多项新增只记一次。Partial 有 808 次交接，其中 3 次有旧目标当时已失效。Mixed 有 840 次，其中 5 次。若要求从交接点起连续 10 个观测保留先前目标，分别有 4/807 和 6/839 次出现缺失，各有 1 次窗口不足。这是目标状态交接，无法从中推断策略的技能边界、意图或接触。
- **边界敏感性。** 两个大文件各有 12 个 timeout。若只用 terminal，分别得到 601 段，出现失效的片段从 29 和 33 变成 30 和 34。此口径跨越 timeout 拼接观测，仅作敏感性对照。
- **归档奖励。** 277,580 行均与同一行当前达标项数一致。没有把环境代码的首次完成加分当成日志的逐行定义。原目标不变时，达标后再离开仍会在本次复核中出现。对比下一行仅限同段相邻观测。

## robomimic Can Paired v1.5

使用 [官方低维文件](https://huggingface.co/datasets/robomimic/robomimic_datasets/blob/74fa018461f479cd9fd15b924a16103012096203/v1.5/can/paired/low_dim_v15.hdf5)，包含全部 200 条轨迹、19,795 次转移。归档指定 PickPlaceCan 和 [robosuite v1.5.1](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.1/robosuite/environments/manipulation/pick_place.py)。按第 3 号箱格的严格空间范围以及 `1 - tanh(10 × 末端到罐心距离) < 0.6` 判定。罐体世界坐标为 `object[7:10]`。这是几何条件，不能证明无接触或受力稳定。

- `next_obs` 复算与 19,795 条奖励逐条一致。若用 `obs`，100 条转移错位。仅按是否进入箱格也与本文件的奖励一致，因此本批数据无法识别额外距离条件的独立贡献。
- 同初态的 100 对示范各有一条末帧达标、一条未达标。先按初始末端位置精确匹配，再对完整初态做绝对容差 1e−12 的核对。官方 train 180 条、valid 20 条，没有初态对跨集合。
- 成功组 95 条仅剩 5 个达标观测，另 5 条仅剩 6 个，均含首次达标观测。**“最后 10 个观测全达标”的计数为 0，而“首次达标后保持 10 个观测”的可评估分母也是 0。** 后者应报告证据不足。不能据此判 100 次失败，也不能宣称长时保持已通过。

## 复现与指标

[提取器](public_extract.py)固定四个原文件的 URL 和 SHA-256。下载使用 HTTPS，约 81 MB。只提交派生事件和表格。重跑时使用新的输出目录，先在独立环境安装下列实测依赖。已有校验通过的同名文件会复用。下方重提取示例适用于 Linux，完全离线时把四个文件放入 `archives`（complete、partial、mixed、can，扩展名 .hdf5），省略 `--download`。

```bash
python3.12 -m venv .public
.public/bin/python -m pip install numpy==2.3.5 h5py==3.16.0
.public/bin/python public_extract.py archives extracted --download
python -S public_audit.py extracted/events.csv recomputed
cmp extracted/events.csv data/events.csv
cmp extracted/alignment.csv data/alignment.csv
cmp recomputed/summary.csv data/summary.csv
cmp recomputed/losses.csv data/losses.csv
```

[评分器](public_audit.py)只读阈值事件，改变目标或阈值必须从原始文件重新提取。事件 `位置:十六进制掩码` 从该位置生效。Kitchen 位值 1、2、4、8 对应微波炉、水壶、灯开关、滑柜（Mixed 为下方炉头）。Can 位值 1 表示几何达标。Kitchen 的 `link` 指向 Partial 段号，Can 指向配对内首个示范编号。

- `ever / simultaneous / final` 分别表示各项目标都曾达标、至少一次同时达标、最后可见观测同时达标。`last10` 检查末 10 个观测，`hit10 / hit_short` 从首次同时达标起检查 10 个观测或标记窗口不足。
- `loss / loss10` 统计曾失效、连续至少 10 个观测有旧目标缺失的段数。`reentry` 为至少一个失效目标再次进入范围，不能据此推断主动补救。`missing_end` 仅检查曾经达标的目标。`multi` 统计至少两个不同目标曾达标的段数。
- `handoffs / absent / prior_gap` 为交接次数、交接当时有旧目标缺失的次数、交接前或当时曾有旧目标缺失的次数。`follow_gap / follow_short` 分别记录后续完整窗口内发生缺失和窗口不足的交接次数。10 个观测是本次诊断窗口，跨数据集不代表相同的物理时长。
