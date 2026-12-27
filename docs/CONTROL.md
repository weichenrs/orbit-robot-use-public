# 从屏幕操作到 VLM 工具调用

[首页](../README.md) · [现有实现](REPRODUCTION.md) · [G2 接入](G2.md)

**设计草案。** 先跑上游原版，下面定义的是跨界面比较所需的最小语义。尚未实现新的 G2 桥接服务。

## 一次决策的边界

1. 环境给出原任务。模型读当前图像和允许的状态，自己选动作与参数。
2. 接口校验观测序号、参考系、单位、幅度和限位。执行器做坐标变换、IK、插值和控制。拒绝时返回理由，不能替模型选另一个物体或偷偷重试。
3. 回传真正下发的动作、实际响应和新观测。模型可以继续、补看、修正或请求结束。裁判独立读取仿真结果。结束请求只表达模型判断。

| 意图 | Panda 现成接口 | G2 对应语义 |
|---|---|---|
| 观察 | `observe()` | 头、左右腕 RGB 与授权的实测关节或末端状态。深度查询、标定、触觉分别登记。 |
| 末端点动 | `moveEE(delta, frame)` | 明确左右臂。以实测 TCP 合成目标，区分基座或工具坐标。毫米转米，角度旋转向量转四元数。 |
| 开合 | `setGripper(mm)` | 用所选夹爪的标定将目标开度映射到执行通道。返回实测值，缺失标未知。 |
| 关节点动 | `jogJoint(i, degrees)` | 可选。核对关节次序、单位和限位，从当前测量生成绝对目标。 |
| 结束 | 界面结束操作 | 记录 `model_done`，读取上游判分。不得向策略暴露成功判据。 |

[Panda 示例](https://github.com/gulucaptain/skydive-GUI/blob/5fe8a495d20258a462dc6dce63c3575e86280185/bridge/example.py) 使用项目根目录的 `python bridge/server.py` 和浏览器 `http://127.0.0.1:8765/#sim`。纯离线 HTML 适合点按钮，Python 调用需服务。只给模型开放允许的子集，剔除调试、重置和直接访问仿真状态的能力。

## 工具调用示意

以下仅说明一次通用点动的结构。数值没有对应物体或预设任务。动作申请和回执分开保存。

~~~json
{"tool":"move_ee","obs_id":17,"action_id":"a9","arm":"right","frame":"base_link","delta_mm":[0,0,5],"rotvec_deg":[0,0,0]}
~~~

回执至少含 `action_id`、`source_obs_id`、`accepted`、实际下发目标、执行状态或拒绝原因、实测末端变化、夹爪读数、动作起止时刻、`next_obs_id` 和新图。分开记录相机时间、墙钟与仿真时间。重复 ID 不重复执行，过期帧按预登记规则拒绝并请求新观测。控制器到位不能推断物体跟随。

## G2 适配时容易混淆的地方

- 按 [官方双臂协议](https://github.com/AgibotTech/genie_sim/blob/ae14ebbae2ddaef81ad304ae8ec702c56c105a95/source/geniesim_benchmark/benchmark_test_docs.md) 选同一种 `JOINT_ABS` 或 `EEF_ABS`。后者采用米和 `[x,y,z,qx,qy,qz,qw]`。明确 `base_link` 与 `arm_base_link` 的变换，未动臂按当前测量保持。夹爪中心、法兰与工具尖端不能混用。
- 先复用 [Agent2Act](https://github.com/AgibotTech/genie_sim/blob/ae14ebbae2ddaef81ad304ae8ec702c56c105a95/source/agent2act/README.md) 的变换与校验。若服务解 IK 就发送关节目标，若仿真端解 IK 就发送末端目标。二者只选一处。先用无物体微移和反向微移检查轴向、量纲与双臂串扰。
- 同模型、同观测、同权限、同动作粒度和预算才适合归因。若按钮只能逐轴点动，函数一次能提交多路点，先限制到共同动作集。若模型或时钟也不同，只报告系统级表现。
- 不开放整题函数、任务技能、场景编号、裁判分数、真值坐标和示范。深度只允许预登记的查询类型与次数。需要额外感知模块时各组共享或另设对照。
