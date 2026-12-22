# ORBIT 文档与源码导航

[项目首页](../.github/README.md) · [运行手册](../README.md) · [贡献指南](../CONTRIBUTING.md)

| 我想做什么 | 从哪里开始 |
|---|---|
| 启动操作台，复现桌面任务 | [运行环境](../README.md#运行) → [关节控制](guides/JOINTS.md) → [同色实例](guides/INSTANCE_LAB.md) |
| 测试真实视觉模型 | [配置服务](../TRANSPORT.md) → [验证样图](guides/PROBE.md) → [联调](../README.md#启用-qwen) |
| 判断改动是否有效 | [本地回归与 RUABench 评测](VALIDATION.md) |
| 接手已有工作 | [当前排期 #8](https://github.com/weichenrs/orbit-robot-use-public/issues/8) → [分支盘点](BRANCHES.md) → [同步方法](SYNC.md) |
| 查历史证据或发布要求 | [迁移说明](MIGRATION.md) · [开发记录](DEVELOPMENT.md) · [路线图](ROADMAP.md) · [发布约定](RELEASE.md) |

## 代码放在哪里

| 路径 | 职责 |
|---|---|
| [orbit/simulation](../orbit/simulation/) | 构造 MuJoCo 场景，定位仓库内的 YAM 和 I2RT 资源 |
| [orbit/perception](../orbit/perception/) | 相机采样、目标检测和罐体姿态 |
| [orbit/planning](../orbit/planning/) | 模型传输、选项约束和指令解析 |
| [orbit/control](../orbit/control/) | 移动托盘跟踪 |
| [web](../web/) | 操作台页面、脚本、样式与 Three.js 许可，由 [studio.py](../studio.py) 提供 |
| [experiments](../experiments/) | 模型探针和跟踪对照实验 |
| [benchmarks](../benchmarks/) | 恢复试验、静态搬运检查与固定布局 |
| [tests](../tests/) | 单元与仿真测试。原有测试模块名继续用于 unittest 和 CI |

## 与在制分支协作

- GitHub 优先显示 [.github/README.md](../.github/README.md)。根目录 README 保留完整命令和实验参数，方便 #13、#15 继续编辑。首页只维护能力边界和导航。
- 新代码优先导入包路径，例如 `from orbit.planning import planner`。旧的 `import planner` 指向同一模块。保留根目录命令可让历史脚本和 Windows 启动器继续运行。
- [control.py](../control.py)、[joint_control.py](../joint_control.py)、[recover.py](../recover.py)、[task_run.py](../task_run.py) 和 [studio.py](../studio.py) 仍由在制功能分支直接修改。对应评审结束后再迁移，避免把新增代码写入兼容入口。
- 前端请求路径不变。合并操作台分支时核对页面改动落在 web/，检查根目录没有第二份前端。#1 的可选 software.js 兼容原路径。
- #34 仍需独立评审。仓库内的 [CI 示例](ci/orbit.yml.example) 不会自动执行。
