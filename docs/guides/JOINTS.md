# 静态桌面关节控制

在仿真虚拟环境运行 `MUJOCO_GL=egl python -m unittest -v test_joint_control`。测试使用 MuJoCo 和本机渲染，无需模型服务。以下 Python 示例使用空闲的静态罐场景，单位为弧度和毫米。

```python
from control import Station
from joint_control import joint_state, start_joint_move, start_transfer

s = Station()
try:
    state = joint_state(s)
    print(state["joints"], state["q_rad"], state["limits_rad"])
    s.camera()
    plan = start_transfer(s, "blue", (290, 260))
    for _ in range(12000):
        s.tick()
        if not s.active:
            break
    if s.active:
        raise TimeoutError("未在控制步预算内结束")
    print(s.phase, s.goal, s.stable)
except Exception as exc:
    s.fault(exc)
    raise
finally:
    s.b.close()
```

单独测试关节目标时，可将示例中 `s.camera()` 与 `start_transfer` 两行替换为以下三行。保持其余循环和异常处理。该操作移动左臂，夹爪不动作。

```python
    target = state["q_rad"].copy()
    target[0] += 0.08
    plan = start_joint_move(s, target)
```

## 接口与验收

- `joint_state(s)` 按 `joints` 的顺序提供六轴实测角度、速度、当前控制指令、力矩和关节限位，字段依次为 `q_rad`、`dq_rad_s`、`q_cmd_rad`、`effort_nm`、`limits_rad`。直接控制接受六个绝对目标角度，使用控制器的限位和运动指令，速度参数为 0.85 rad/s。
- `start_transfer` 使用最近 0.55 秒内的 RGB-D 定位。只处理已有颜色键对应的桌面直立罐。先检查工作区、罐体与静态挡板的间距、其他已识别罐子的占用，再对各段采样点求逆解。返回的 `legs` 记录机械臂的关节目标点，夹爪单独控制。实际执行时序由控制器生成。
- 两个启动函数都在控制线程调用，返回时动作刚开始。执行期间继续调用 `s.tick()`，可用 `s.submit({"op": "stop"})` 中止。忙碌、暂停、故障、夹爪有接触或使用移动托盘时拒绝启动。重新观察和刷新目标由调用方负责。
- 放置使用原有静态工作台物理验收，检查目标双指接触、抬升、松爪后稳定性与中心误差。以 `s.phase == "放置成功"` 确认成功。运动完成、观测到目标和放置成功是三个独立条件。

## 限制

仅用于 MuJoCo 仿真。关节目标满足角度限位并不保证路径无碰撞。抓放检查只覆盖固定挡板、已识别罐的落点间距和逆解，不提供完整的机械臂扫掠体碰撞检测或动态避障。首次接近要求末端高度至少 90 mm，并应从已知空闲姿态开始。改变工作台几何或夹具时需要重新验证。模型应选择目标和区域，关节目标由本地代码生成。
