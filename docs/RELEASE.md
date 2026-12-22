# 可选工程规范 · dev 到 main

适用于维护稳定版和开发版的项目。项目在 CONTRIBUTING.md 明确采用后生效。单分支文档库可直接从 main 建短分支提 PR。

- 多分支项目从最新 dev 建 feat/、fix/、test/、docs/ 或 chore/ 短分支，PR 到 dev。main 保存稳定版本。
- 采用 Conventional Commits，如 fix(parser): reject empty input。每次提交聚焦一个目的。合并长期分支使用 merge commit，保留历史，不强推共享分支。
- 修复问题先复现并补回归用例。先跑相关检查，再按影响扩大范围。实验保留基线、失败样例和复现条件。交付前复查完整 diff。
- PR 说明动机、范围、复现命令、期望与实测、未验证项和回滚方式。检查失败时先查明原因，不能把跳过当通过。建议用分支保护强制 PR 和必要检查，团队具备条件时要求独立评审。

## 发版与恢复

1. 从 dev 开 Draft PR 到 main。按 SemVer 选择版本，记录变更、兼容性、候选 SHA 和上个稳定 SHA。候选变化后重新验收。
2. 核对 CI、项目专项测试、许可及发布范围。人工复核后合并。确认 main 检查通过，再对合并 SHA 建不可移动的 annotated tag，发布 Release，附变更、依赖、校验和与限制。
3. 将 main 合回 dev，只有历史差异时可快进。紧急修复从 main 建 hotfix/，补测试，PR 到 main，发布补丁并同步 dev。
4. 回滚从 main 建 hotfix/rollback，确认合并提交第一父节点是预期基线，再用 git revert -m 1 <merge-sha> 创建反向提交并走相同检查。禁止移动旧标签。重新引入前评审撤销的恢复和修复。

下游在项目文档记录本文件的固定提交链接，离线副本随升级 PR 一起更新。专项命令和验收标准留在下游。
