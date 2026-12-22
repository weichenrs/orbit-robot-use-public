# ORBIT

**机器人抓空后，怎样判断该重试、换个位置观察，还是停下来？**

ORBIT 用 MuJoCo 模拟桌面机械臂。你可以给出中文指令，让机械臂从相机画面中选择饮料罐、执行搬运，再用接触力和新画面检查结果。默认使用本地规则，无需下载模型。

[运行手册](../README.md) · [模型接入](../TRANSPORT.md) · [实验与验证](../docs/VALIDATION.md) · [文档目录](../docs/README.md) · [研发队列](https://github.com/weichenrs/orbit-robot-use-public/issues/8)

| 第一次观察 | 目标移动后再次观察 |
|:---:|:---:|
| ![夹爪下方的红、蓝、黄三罐](../samples/0.jpg) | ![红罐已偏离首次抓取位置](../samples/retry.jpg) |
| 选择红罐，记录第一次定位 | 比较红罐和夹爪的位置，重新定位 |

这两张图来自仓库的视觉测试样本。一次恢复是否成功，还要检查抬升时的双指接触和撤手后的稳定性。

## 第一次运行

Linux 需要 Python 3.12、可用的 EGL 驱动和支持 WebGL 的浏览器。在仓库根目录执行以下命令。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-linux.txt
bash start.sh
```

打开 [本机操作台](http://127.0.0.1:8767/)，选择「饮料罐分拣」，输入「把画面最右边的罐子移到桌面中央」。再切到「抓空恢复」，对照允许和关闭重试时的结果。

Windows 用户先准备好仓库内的 `.venv` 和依赖，再双击 `Start.cmd`。[平台要求和离线运行](../README.md#运行)

## 能力与边界

| 要验证的问题 | 可用入口 | 当前边界 |
|---|---|---|
| 能否按颜色或画面方位搬运？ | [静态桌面搬运](../README.md#静态桌面搬运) | 规则解析支持一至三步明确指令 |
| 两个红罐怎样区分？ | [同色实例实验](../docs/guides/INSTANCE_LAB.md) | 命令行实验，歧义指令应在运动前被拒绝 |
| 抓空后能否恢复或安全停止？ | [六场景回归](../docs/VALIDATION.md) | 固定条件，不能外推到任意布局 |
| 视觉模型能否独立选择目标？ | [模型探针](../docs/guides/PROBE.md) | 需另接推理服务，模拟响应只验证接口 |
| 整句规划能否直接完成堆叠？ | [堆叠 #40](https://github.com/weichenrs/orbit-robot-use-public/pull/40) · [预览 #41](https://github.com/weichenrs/orbit-robot-use-public/pull/41) | 两项独立实验，带载承托未通过 |

## 从指令到验收

```mermaid
flowchart LR
  A[中文指令] --> B[规则或视觉模型]
  C[相机观测] --> B
  B --> D[目标与动作]
  D --> E[仿真执行]
  E --> F{接触与视觉复核}
  F -->|成功| G[记录结果]
  F -->|允许重试| C
  F -->|证据不足或耗尽次数| H[停止]
```

## 参与开发

稳定版本看 `main`，新工作从 `dev` 建分支。先在 [#8](https://github.com/weichenrs/orbit-robot-use-public/issues/8) 核对认领，再查 [分支与评审关系](../docs/BRANCHES.md)。实验分支中的功能需单独验收。

[源码导航](../docs/README.md) · [贡献指南](../CONTRIBUTING.md) · [长期路线](../docs/ROADMAP.md) · [开放评审](https://github.com/weichenrs/orbit-robot-use-public/pulls)
