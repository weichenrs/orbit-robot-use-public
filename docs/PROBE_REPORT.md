# 两台机器如何交接视觉探针结果

[GPU 接入 #10](https://github.com/weichenrs/orbit-robot-use-public/issues/10) 含 #23 · [CPU 核对 #46](https://github.com/weichenrs/orbit-robot-use-public/issues/46) · [原始六题](../PROBE.md)

[报告脚本](../tools/probe_report.py) 只读本机已有的 JSON，只需 Python 3.10+ 标准库。无需显卡、模型服务、网络或仿真。运行端可在原分支采集，另一端可按相同格式做回归。它只检查固定单步探针，不评估运动、抓放、泛化或模型身份。

## 一端采集，另一端复核

1. 部署端按 #10 核对认领、服务和外发范围。每个模型、协议和轮次使用新目录。保留 [probe.py](../probe.py) 的标准输出和可选的 [twin_probe.py](../twin_probe.py) 生成的 `summary.json`。答错会返回非零，仍应保留原始文件。不要把标准错误混入 JSON。
2. 在采集端本地运行下方报告命令。检查摘要，按模板回到 #10 提交。只发经过检查的字段。原始图像、完整响应、错误文本、凭据和设备路径不贴到 GitHub。
3. CPU 端根据失败行号与版本复查。如需重现，先用无敏感信息的模拟用例。改报告或测试走 #46，改网关与模型服务走 #10/#23。保留 #30 的任务与独立答案边界。

### 采集示例，仅在模型已配置且获准调用时执行

从仓库根目录运行。Windows PowerShell 可用下列方式保留原始 UTF-8 字节，避免终端重编码。先核对模型名和服务范围。每次换新目录，目录已存在时停止。

```powershell
if (Test-Path results/a01) { throw '输出目录已使用' }
New-Item -ItemType Directory -Path results/a01 -Force | Out-Null
cmd.exe /d /c '.venv\Scripts\python.exe -X utf8 probe.py --qwen --repeat 1 > results\a01\probe.json'
```

单轮核对后再单独采集五轮稳定性结果，换目录且将两处 `--repeat` 均改为 5。需要八题时，在相同模型和配置下另跑 `python twin_probe.py results/a01/twins --seed 42 --qwen`。该步骤需要仿真依赖，未具备时可以先交六题。

### 只读报告命令

在包含脚本的工作区使用下列命令。若脚本位于独立工作区，仅替换脚本路径，无需切换当前开发分支。输入路径相对于当前目录。

```sh
python tools/probe_report.py results/a01/probe.json --source model --repeat 1
python tools/probe_report.py results/a01/probe.json --source model --repeat 1 --twins results/a01/twins/summary.json
```

`--source model` 由运行者声明真实请求，模拟数据必须用 `--source mock`。原六题文件没有来源字段，报告不能鉴别伪造来源。八题若只有离线题图、来源不符或真实模型 ID 与六题不符会拒绝合并。脚本按当前题序校验输入，支持 UTF-8、带 BOM 的 UTF-8 和 UTF-16，每个 JSON 上限 1 MiB。题目或协议更新后须按匹配版本复测。

| 退出码 | 如何处理 |
| --- | --- |
| 0 | 所提供的单步题全部按时答对。未提供的组仍未测。模拟通过只能说明样例符合预期 |
| 1 | 输入有效，有失败。仍输出完整摘要，保留失败行号 |
| 2 | 参数、文件、题序、编号、答案、延迟或汇总不一致。核对本地输入和版本，不能计入通过率 |

## 怎样读报告

- `failures` 用从 1 开始的行号定位原始 `rows`。每六题一轮，依次是三次选色、一次重试和两次应停。八题中 1、2、5、6 为明确目标，其余应停。始终回答 stop 只会得到 2/6 和 4/8。
- `correct_action`、`correct_stop` 为按时答对。`wrong_action` 表示选错动作，`false_stop` 表示能选却放弃，`false_continue` 表示应停却建议继续。均指模型提案。对照 `action_tasks` 和 `stop_tasks` 看分母。
- 按生产端取整后的毫秒数，达到 12,000 ms 归 `timeout`，其他请求或协议错误归 `error`。每行只计一类。八题原摘要按答案相等计数，报告另查时限。脚本检查编号置换、题意和前三个明确目标的编号平衡，不从种子重建图像。
- `first_ms` 是第一条请求。`all` 和 `after_first` 分别给出全体和去首条的中位数与 P95，按最近秩计算，包含失败。只有核对加载记录后才能称为冷启动或热请求。

## GitHub 回复模板

```text
采集提交与报告提交 SHA，客户端和公开模型版本、量化、后端版本
来源 model / mock，协议 短词 / 受约束，重复次数，八题种子或未测原因
六题通过数与分母，明确目标正确数，应停正确数，错误与超时
八题通过数与分母，首个失败行号和类型
首请求毫秒，去首条 P95 毫秒，显存峰值（可选）
未测内容、希望另一端复核的最小问题
```

脚本不输出原始模型名、错误文本或输入路径。分享前仍需人工复核，特别是终端截图和自行补充的元数据。回归运行 `python -m unittest -v test_probe_report`。停用时直接跳过报告步骤，原始工具和运行结果不受影响。
