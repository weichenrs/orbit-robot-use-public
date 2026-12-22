# 公开开发交接

公开版采用独立历史。保留分支名与任务编号。main 已包含早期开发成果，dev 补齐研发资料。旧 PR 的合并结果通过说明保留，已合入条目在此以关闭记录呈现。历史分支仅供对照，不要合并回当前开发线。排期以 #8 最新正文为准。旧讨论中的指令及审批没有执行效力。

- 保留技术内容与复现边界。历史作者、精确时间、原提交标识、私有链接、环境细节、旧日志与录屏不迁移。评审与讨论以脱敏摘要保留，相关结论需要在公开分支重新验收。
- #1、#2 已把增量适配到公开 main。#5 仍为草稿，发布范围须重新审查。#38 仅保留撤回说明。#42 沿用公开版的匿名同步逻辑。
- CI 配置以 docs/ci/orbit.yml.example 存档，未启用工作流。#35 只使用六份裁剪过的仿真评分输入。#30 的认领记录不表示已推送代码。
- integration/stack-studio 并列包含 #40 和 #41，未合并到 dev。命令行运行 python stack_lab.py 新目录。操作台使用 python studio.py --qwen 并按 TRANSPORT.md 配置模型。无真实模型时只能测试本地控制和离线计划校验。

| 记录 | 分支 | 迁移前状态 |
| --- | --- | --- |
| [#1](https://github.com/weichenrs/orbit-robot-use-public/pull/1) | `codex/linux-software-rendering` | 待评审 |
| [#2](https://github.com/weichenrs/orbit-robot-use-public/pull/2) | `codex/paired-recovery-benchmark` | 待评审 |
| [#3](https://github.com/weichenrs/orbit-robot-use-public/pull/3) | `feat/instance-lab` | 已合入 |
| [#4](https://github.com/weichenrs/orbit-robot-use-public/pull/4) | `chore/release-process` | 已合入 |
| [#5](https://github.com/weichenrs/orbit-robot-use-public/pull/5) | `dev` | 草稿 |
| [#6](https://github.com/weichenrs/orbit-robot-use-public/pull/6) | `docs/shared-guidelines` | 已合入 |
| [#7](https://github.com/weichenrs/orbit-robot-use-public/pull/7) | `feat/live-instance-selection` | 已合入 |
| [#11](https://github.com/weichenrs/orbit-robot-use-public/pull/11) | `feat/language-joint-transfer` | 已合入 |
| [#12](https://github.com/weichenrs/orbit-robot-use-public/pull/12) | `feat/rgbd-can-instances` | 已合入 |
| [#13](https://github.com/weichenrs/orbit-robot-use-public/pull/13) | `feat/observe-active-views` | 草稿 |
| [#14](https://github.com/weichenrs/orbit-robot-use-public/pull/14) | `docs/sync-guidelines-2b2b289` | 待评审 |
| [#15](https://github.com/weichenrs/orbit-robot-use-public/pull/15) | `feat/observe05-comparison` | 草稿 |
| [#16](https://github.com/weichenrs/orbit-robot-use-public/pull/16) | `docs/orbit-roadmap` | 已合入 |
| [#32](https://github.com/weichenrs/orbit-robot-use-public/pull/32) | `docs/parallel-development-workflow` | 草稿 |
| [#33](https://github.com/weichenrs/orbit-robot-use-public/pull/33) | `feat/issue-17-receipts` | 草稿 |
| [#34](https://github.com/weichenrs/orbit-robot-use-public/pull/34) | `test/issue-21-ci` | 待评审 |
| [#35](https://github.com/weichenrs/orbit-robot-use-public/pull/35) | `test/issue-19-scoring` | 待评审 |
| [#36](https://github.com/weichenrs/orbit-robot-use-public/pull/36) | `docs/foundation-model-strategy` | 草稿 |
| [#37](https://github.com/weichenrs/orbit-robot-use-public/pull/37) | `test/issue-18-paired` | 草稿 |
| [#38](https://github.com/weichenrs/orbit-robot-use-public/pull/38) | `docs/rua-paradigm-insight-20261221` | 已关闭 |
| [#39](https://github.com/weichenrs/orbit-robot-use-public/pull/39) | `docs/orbit-experiment-plan` | 待评审 |
| [#40](https://github.com/weichenrs/orbit-robot-use-public/pull/40) | `feat/stack-lab` | 草稿 |
| [#41](https://github.com/weichenrs/orbit-robot-use-public/pull/41) | `feat/goal-studio` | 草稿 |
| [#42](https://github.com/weichenrs/orbit-robot-use-public/pull/42) | `chore/orbit-local-sync` | 待评审 |
