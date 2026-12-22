# ORBIT 并行协作与交接

任务入口：[Epic #8](https://github.com/weichenrs/orbit-robot-use-public/issues/8)。研究路线以 ROADMAP.md 为准，已有实验和复现以 DEVELOPMENT.md 为准，单个任务的即时进展以对应 Issue、分支与 PR 为准。遵循 AGENTS.md、CONTRIBUTING.md、docs/RELEASE.md；本文件不替代它们。

## 认领流程

1. 先读取 Epic 及目标 Issue，检查状态标签、评论、已有分支和 PR。只有 Ready 可以启动实现；Blocked/Backlog 须确认依赖、由集成方协调转 Ready。
2. 在 Issue 评论中声明 GitHub 账号、Codex 客户端/任务、计划分支和 origin/dev 基准 SHA，确认无其他认领。认领冲突先协调，不并行推进重复实现。
3. 从最新 origin/dev 创建短分支（例如 feat/issue-17-receipts），或接续明确关联的已有分支。不同客户端使用独立工作目录或工作树，不共享未提交改动。
4. 变更仅限任务范围。跨模块合同或公共文件调整先在相关 Issue/PR 说明并协调；不强推共享分支。
5. 本地测试后推送独立分支，向 dev 提 Draft PR，写明 Ref #编号；验收满足后由授权人员评审、合并和关闭。若任务在 dev 完成而自动关闭未触发，请人工关闭；不依靠 Closes 自动状态作为验收。
6. 交接评论附当前 SHA、完成范围、实际验证、失败证据位置、未验证项、复现命令及下一步。不同设备继续工作前拉取远程分支，核对提交和本地改动。

## 临时模块责任边界

| 方向 | 任务 | 主要代码边界 |
|---|---|---|
| Model | #10, #23 | probe.py、twin_probe.py、planner.py、模型传输 |
| Perception | #24, #25 | vision.py、can_pose.py、instance_monitor.py、tracking_eval.py |
| Harness | #17, #22, #27, #26 | 新增回执/回放、效果判断、记忆、调度；独立评分不作为策略输入 |
| Execution | #28, #31 | recover.py、task_run.py、control.py、独立 G2 适配 |
| Benchmark | #18, #19, #30 | benchmark.py、compare05.py、评测夹具与评分 |
| Infra | #21, #20, #29 | CI、环境、后端适配、集成检查 |

以上是协调边界而非永久 CODEOWNERS；共享代码修改需经相关任务负责方协调。README.md、SHA256SUMS 和 DEVELOPMENT.md 等公共文件由集成者协调，每个功能 PR 用独立文档或 Issue 保存其自身证据。studio.py 涉及 #13、#1 及多个模块，避免无协调的并行修改。

## 状态和任务标签

- area:*、priority:P0/P1/P2 表示方向与优先级；requires:* 表示运行前提。
- status:backlog 表示规划；status:blocked 表示硬依赖或资源受阻；status:ready 表示可认领且未完成。
- 认领后使用 status:in-progress；提交正式评审后 status:review；遇到阻碍重新标 blocked 并说明。
- 一个 Issue 在任一时刻只保留一个 status:* 标签，标题状态同步更新；已完成以关闭状态和验收证据为准。
- GitHub 任务清单、普通引用和标签不自动阻止合并或重复认领，集成者须检查门禁。尚未配置自动化 Project 同步。

## 验收与安全边界

记录基准、实际版本、配置、种子、环境、命令、结果与失败样例；真实模型、模拟响应、本地规则、外部演示分别报告。异常不能视为正确拒绝，跳过不能视为测试通过。使用公开仿真材料；不上传凭据、私有路径、原始会话或未经授权的资产，不连接真机。未经明确授权不自动合并、改可见性、发布或修改账号设置。

## 阶段依赖

先完成 #13 → #15 的评审和回归，#14 独立评审。首轮 #10、#17、#18、#19、#21 可并行（#18 先检查已有 #2）。#17 → #22 → #28 是同步 Harness 主路径；#24 等待 #13；#30 等待真实模型、执行和评测集。其余后续任务在 #8 中追踪，勿提前重复实现。#9 暂缓。
