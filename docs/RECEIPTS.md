# ORBIT 05.1 · 回执合同与离线回放（v1 候选）

关联 #17；本模块完全离线，不导入控制器、MuJoCo、模型或网络客户端。它消费历史记录，只检查事件关联、生命周期与证据时效，**不会下发新动作**。历史 dispatch 被接受只表示该记录满足当前合同，不代表实机或仿真实际实现。语义上的抓牢与后置条件判定由 #22 另行实现，控制集成由 #28 负责。

## v1 格式

输入 JSON 对象为 `{"schema_version": 1, "events": [...]}`，单个文件对应一个 episode、按记录顺序排列。除了 grade 流，每件事件都有 kind、event_id、episode、generation、wall_ms（同一单调时钟域的毫秒）、tick（非负整数仿真拍）。事件 ID、观测 ID、动作 ID 在 episode 内唯一；generation 由观测推进。仿真拍可随新代次重置，墙钟不可倒退。禁止用墙钟补造仿真拍。

| kind | 专有字段 | 含义 |
| --- | --- | --- |
| observation | observation_id, target, active, valid_until_ms, budget（可选，非负整数；remaining_actions 可用） | 最新观测及任务状态，active=false 取消，目标切换须新代次 |
| proposal | observation_id, action_id, target, skill, parent_action_id（首动作为空） | 受观测约束的提案 |
| dispatch | observation_id, action_id, target | 历史下发，仅记录，不执行 |
| receipt | observation_id, target, action_id, execution, effect（可省略为 unknown）, evidence, reason | 执行回执，可包含效果声明，不自动授权后继 |
| verdict | observation_id, target, action_id, effect, evidence, reason, allowed_next | 独立于函数返回值的效果判断；异步过期须重新观察与判断 |
| grade | 独立评价载荷 | 单独保存，不进入生命周期、时钟、去重集合或决策 |

execution 枚举：rejected、running、completed、aborted、unknown。effect 枚举：satisfied、violated、unknown。证据对象严格使用 kind、source（measured/inferred，unknown 不可授权）、tick、wall_ms、valid_until_ms、value。value 为 JSON 非空标量；证据时间不能在未来，过期边界为 wall_ms >= valid_until_ms。后继提案/历史下发至少依赖当前父动作 completed、独立 verdict satisfied、明确 allowed_next、当前观测以及有效证据；至少有一条 measured 证据。此规则仅为合同守卫，不会自行判断物理意义、碰撞或可抓性。未知或冲突终态不自动重试；由后续控制与恢复逻辑决定安全动作。当前预算仅记录并检查观测提供的 remaining_actions，不是完整预算调度器。

示例（合成，不是实测），首动作仅由当前观测许可：

```json
{"schema_version":1,"events":[
  {"kind":"observation","event_id":"e1","episode":"demo","generation":1,"wall_ms":10,"tick":1,"observation_id":"o1","target":"can-2","active":true,"valid_until_ms":200,"budget":{"remaining_actions":2}},
  {"kind":"proposal","event_id":"e2","episode":"demo","generation":1,"wall_ms":20,"tick":2,"observation_id":"o1","target":"can-2","action_id":"a1","skill":"grasp","parent_action_id":null},
  {"kind":"dispatch","event_id":"e3","episode":"demo","generation":1,"wall_ms":30,"tick":3,"observation_id":"o1","target":"can-2","action_id":"a1"},
  {"kind":"receipt","event_id":"e4","episode":"demo","generation":1,"wall_ms":40,"tick":4,"observation_id":"o1","target":"can-2","action_id":"a1","execution":"completed","effect":"unknown"},
  {"kind":"verdict","event_id":"e5","episode":"demo","generation":1,"wall_ms":50,"tick":5,"observation_id":"o1","target":"can-2","action_id":"a1","effect":"satisfied","allowed_next":["place"],"evidence":[{"kind":"example_contact","source":"measured","tick":4,"wall_ms":40,"valid_until_ms":100,"value":true}]},
  {"kind":"proposal","event_id":"e6","episode":"demo","generation":1,"wall_ms":60,"tick":6,"observation_id":"o1","target":"can-2","action_id":"a2","skill":"place","parent_action_id":"a1"}
]}
```

回放结果分别输出 decisions、state、grades、actions_emitted（恒为 0）。state 是内部审计状态，不是模型提示词；C2/A2 应只提取允许的观测与回执字段，不能直接把审计或 grade 传给模型。固定输入无随机、墙钟读取或外部 IO，CLI 只读文件并输出到 stdout。

## 复现

```bash
python -m unittest -v test_receipts
python replay05.py events.json
python replay05.py evidence/final/red-once-1/audit.json --legacy
```

旧 trial.py 审计只有 id、note、t（秒）、wall（单调秒）等记录。--legacy 保留确知时间与原注释，generation、tick、观测/动作/目标 ID 一律 null，动作与效果 unknown、actionable=false；旧 result/hold 进入 grades 隔离域。缺少精确因果关系就不制造新回执。以后由真实事件生产者填充合同。

测试覆盖确定性、取消后迟到回复、重复回执及动作 ID、目标变更、过期证据、评分移除不改变状态、未知/异常字段、预算/时钟及只读 CLI。保留源记录，不会修改审计文件。当前没有接入原控制流程、验证实际运动或模型决策增强，跨进程时钟域和完整调度由后续任务处理。
