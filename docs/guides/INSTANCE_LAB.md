# ORBIT 04 · 实例选择实验与交接记录

2026-12-17 | feat/instance-lab | 基线 ORBIT 03 | 只读仿真样图

## 五分钟复现

在仓库根目录使用 Python 3.12，最小依赖为 numpy 和 opencv-python-headless。已有仿真环境可直接使用。输出目录每次换新名字。

```bash
python -m unittest test_instance_lab
python instance_lab.py demo01
```

查看 demo01 下的五张编号图和 results.json。xywh 为左上角及宽高，单位像素。编号从 1 开始按左边界排序，仅当前帧有效。默认 answer=null 表示未请求模型。完整仿真环境另跑 python test_adapter.py。

网关适配和最新进展见 [模型接入](../../TRANSPORT.md) 与 [开发计划](../DEVELOPMENT.md)。已有本机 vLLM 视觉服务时，将 ORBIT_MODEL 设为服务实际提供的模型名（PowerShell 用 $env:ORBIT_MODEL，Bash 用 export）。本机默认沿用 planner.py 的多模态消息与 structured_outputs.choice 协议。只使用公开样图与测试指令。

```bash
python instance_lab.py spatial01 --qwen --goal "拿最右边的饮料罐"
python instance_lab.py missing01 --qwen --goal "拿红罐"
```

默认 127.0.0.1 端口 8000，可用 --port 修改。前一组 0/1/2 应选 3，后一组 3.jpg 应 stop。右侧编号可由排序猜出，需同时测颜色置换、缺失与随机编号才能评价视觉理解。错误看 error、ms，禁止把异常当成正确拒绝。无框直接 stop。此入口不控制机械臂。

## 实测与局限

- Windows 离线 0/1/2/3/retry 候选数 3/3/3/2/3。只统计框数，未测 IoU。依赖固定尺寸、饱和度和面积，粘连、低饱和度、相机变化可能失败。
- test_instance_lab 通过。两个分离的同色合成矩形产生两个框，模拟 HTTP 接受 2、拒绝 3，无框停止。旧 test_adapter 通过模拟 HTTP 抓空恢复与放置。真实 Qwen、Linux、G2 联动均待验证。
- 旧 vision.detect 按颜色合并点云，旧 planner.choose 限定颜色。新实验独立运行。禁止把编号转回颜色后直接抓取同色物体。

## 下一步与验收

1. perception 分支。生成随机布局、同色双罐、缺失、遮挡、不同光照各 20 个固定种子。对比当前规则与 [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO) 文本检测、[SAM 2](https://github.com/facebookresearch/sam2) 掩膜跟踪。记录召回率、误选率、拒绝率、P95 延迟，真值只供评分。操作台并排显示原图、掩膜、指令、模型选择和拒绝原因。
2. grounding 分支。统一候选为 frame_id、instance_id、mask、时间、深度与相机内外参。选择器只返回本帧 ID 或 stop。用掩膜内深度反投影，动作前重新观察，关联歧义、过期或不可达即停。与旧版同种子对比双指接触、重试次数、释放后稳定时间，保留失败回放。
3. sim-backend 分支。先把 MuJoCo 的 reset(seed)、observe()、step(action, dt)、contacts()、close() 包装成接口，统一米、秒、牛顿和坐标变换。机器人适配器单独负责关节映射、夹爪、IK 与限位。先复跑 trial.py 六场景含预期失败，再在同一引擎接 G2 简化夹爪，复测两次成功和偏移抓空。禁止复用 YAM 标定。
4. genie-sim 分支。评估 [Genie Sim](https://github.com/AgibotTech/genie_sim) 资产许可、驱动和传感器支持。先验证静态重投影与时钟，再比较相同任务的接触、放置误差与失败类型。跨引擎不要求轨迹逐帧相等。仅限仿真。

## 维护约定

main 保留稳定演示，每个实验独立分支和 PR。后续每次交接追加日期、基线、命令、结果、失败样例和下一步，代码与测试分开提交。外部发布前核对历史、录像、模型资产及第三方许可，优先从可分发文件生成干净公开版。换账号需具备仓库读取权限。宣传材料标明仿真、模型版本、样本数及失败率。
