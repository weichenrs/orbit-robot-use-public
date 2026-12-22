# 公开迁移后的分支盘点

2026-12-22 · 整理前的快照，基于 main `a3c5cc8` 和 dev `5b65eed`。27 条远程分支，16 个开放 PR（含 9 个草稿），8 个已关闭 PR。dev 同时是 #5 的来源。当前状态见 [PR 列表](https://github.com/weichenrs/orbit-robot-use-public/pulls)，认领和排期见 [#8](https://github.com/weichenrs/orbit-robot-use-public/issues/8)。

## 先选基线

- `main` 是稳定入口。#1、#2、#5 目标为 main，合入前要单独复核来源与范围。
- `dev` 是新工作的起点。盘点时相对 main 只多七份文档和配置示例，尚未整合下面的实验。
- `integration/stack-studio` 只用于联合试用 #40、#41。两者独立评审，预览不会驱动堆叠。
- `feat/studio-instance-tracking` 已包含在 #13 的提交历史中，保留供对照，无需另行合并。

## 哪些改动需要一起审

对整理前 16 个开放 PR 的来源提交两两运行 `git merge-tree --write-tree`，120 对中有 5 对存在文本冲突。下表是原有冲突，文件名按整理前路径列出。自动合并成功仍需功能验收。

| 冲突组合 | 文件 | 建议顺序 |
|---|---|---|
| #2 × #37 | BENCHMARK.md、benchmark.py、test_benchmark.py、verify_benchmark.py | 先核对 #2 在 recover.py 的改动，再把 #37 的布局验证和配对检查作为增量验收。两者没有祖先关系。 |
| #13 × #39、#15 × #39 | docs/DEVELOPMENT.md | 保留 #39 的排期入口，按 #13、#15 顺序补入各自实验记录。 |
| #13 × #41、#15 × #41 | app.js、studio.py、style.css | 对照实例跟踪和规划页签，合并一次共享界面后复测两套操作。#40 与 #41 的组合试用未覆盖这些冲突。 |

跟踪分支 → #13 → #15 是同一提交链。用 `git diff origin/feat/observe-active-views..origin/feat/observe05-comparison` 可直接看 #15 独有的 7 个文件变更。合入 #13 前若采用压缩合并，需重新核对 #15 的比较基线。

## 开放评审

文件数按各 PR 相对其目标分支的差异计算。草稿和开放状态均不代表验收通过。

| PR | 来源 | 目标 | 状态 | 文件数 | 下一步 |
|---|---|---|---|---:|---|
| [#1](https://github.com/weichenrs/orbit-robot-use-public/pull/1) | `codex/linux-software-rendering` | main | 开放 | 4 | 独立复测无 WebGL 渲染。兼容根目录 software.js，后续随前端移入 web/。 |
| [#2](https://github.com/weichenrs/orbit-robot-use-public/pull/2) | `codex/paired-recovery-benchmark` | main | 开放 | 5 | 先核验恢复基线，和 #37 对照增量，避免重复引入。 |
| [#5](https://github.com/weichenrs/orbit-robot-use-public/pull/5) | `dev` | main | 草稿 | 7 | 按当前 dev 差异重定范围，复核许可和回归后再定版。 |
| [#13](https://github.com/weichenrs/orbit-robot-use-public/pull/13) | `feat/observe-active-views` | dev | 草稿 | 19 | 先审主动观察与跟踪，再审 #15。与 #41 协调操作台。 |
| [#14](https://github.com/weichenrs/orbit-robot-use-public/pull/14) | `docs/sync-guidelines-2b2b289` | dev | 开放 | 2 | 与 #32 对齐隐私规范，保留公开仓边界。 |
| [#15](https://github.com/weichenrs/orbit-robot-use-public/pull/15) | `feat/observe05-comparison` | dev | 草稿 | 24 | 含 #13 的工作，在 #13 后只验新增对照。 |
| [#32](https://github.com/weichenrs/orbit-robot-use-public/pull/32) | `docs/parallel-development-workflow` | dev | 草稿 | 2 | 与 #14 对齐，保留 #8 认领入口。 |
| [#33](https://github.com/weichenrs/orbit-robot-use-public/pull/33) | `feat/issue-17-receipts` | dev | 草稿 | 4 | 先冻结技能回执，再解锁 #22，随后推进 #28。 |
| [#34](https://github.com/weichenrs/orbit-robot-use-public/pull/34) | `test/issue-21-ci` | dev | 开放 | 5 | 分开验收快速测试和仿真。工作流目前是示例。快速集引用缺失的 evidence/final/summary.json，须先补独立测试样例。 |
| [#35](https://github.com/weichenrs/orbit-robot-use-public/pull/35) | `test/issue-19-scoring` | dev | 开放 | 10 | 独立复核裁剪输入和失败分类，再给 #30 使用。 |
| [#36](https://github.com/weichenrs/orbit-robot-use-public/pull/36) | `docs/foundation-model-strategy` | dev | 草稿 | 4 | 与 #39 区分长期研究目标和当前排期。 |
| [#37](https://github.com/weichenrs/orbit-robot-use-public/pull/37) | `test/issue-18-paired` | dev | 草稿 | 4 | 对照 #2，复核布局、扰动和配对种子。 |
| [#39](https://github.com/weichenrs/orbit-robot-use-public/pull/39) | `docs/orbit-experiment-plan` | dev | 开放 | 2 | 与 #36 协调，以 #8 最新正文为准。 |
| [#40](https://github.com/weichenrs/orbit-robot-use-public/pull/40) | `feat/stack-lab` | dev | 草稿 | 5 | 独立复验稳定性。带载承托失败，保留失败记录。 |
| [#41](https://github.com/weichenrs/orbit-robot-use-public/pull/41) | `feat/goal-studio` | dev | 草稿 | 7 | 复验预览与手动控制，勿将计划当成动作结果。 |
| [#42](https://github.com/weichenrs/orbit-robot-use-public/pull/42) | `chore/orbit-local-sync` | dev | 开放 | 2 | 复测非仓库目录、已有工作树与重复同步。 |

## 历史对照

公开仓采用独立历史，以下分支只供查证。迁移前已吸收的成果不能按公开仓的关闭状态再次合并。[迁移记录](MIGRATION.md) 解释了验收边界。

- [#3](https://github.com/weichenrs/orbit-robot-use-public/pull/3) `feat/instance-lab` · 迁移前已合入
- [#4](https://github.com/weichenrs/orbit-robot-use-public/pull/4) `chore/release-process` · 迁移前已合入
- [#6](https://github.com/weichenrs/orbit-robot-use-public/pull/6) `docs/shared-guidelines` · 迁移前已合入
- [#7](https://github.com/weichenrs/orbit-robot-use-public/pull/7) `feat/live-instance-selection` · 迁移前已合入
- [#11](https://github.com/weichenrs/orbit-robot-use-public/pull/11) `feat/language-joint-transfer` · 迁移前已合入
- [#12](https://github.com/weichenrs/orbit-robot-use-public/pull/12) `feat/rgbd-can-instances` · 迁移前已合入
- [#16](https://github.com/weichenrs/orbit-robot-use-public/pull/16) `docs/orbit-roadmap` · 迁移前已合入
- [#38](https://github.com/weichenrs/orbit-robot-use-public/pull/38) `docs/rua-paradigm-insight-20261221` · 已撤回，不接续
