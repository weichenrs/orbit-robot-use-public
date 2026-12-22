# 先验证 Qwen3.8-27B-FP8 视觉决策

此包只有 Python 标准库脚本和五张公开模型生成的仿真视图。无需 MuJoCo、真机、公司画面或网络下载。由使用者按所在环境流程手动转移。脚本将包内图片和固定题目发给推理服务。默认使用 127.0.0.1:8000/v1，设置 ORBIT_BASE 时使用指定网关及可选的 ORBIT_API_KEY。只使用允许外发的材料。默认不启动模型服务。

## 使用方法

已有本机 vLLM 服务时，使用其实际的模型别名。保持图像输入与结构化输出可用。若自行部署，可在独立的 vLLM 环境中从已有权重启动。以下参数是单卡低并发起点，未在 Linux 上实测。

```bash
vllm serve /path/to/Qwen3.8-27B-FP8 \
  --served-model-name Qwen/Qwen3.8-27B-FP8 \
  --host 127.0.0.1 --port 8000 --max-model-len 8192 --max-num-seqs 1
```

在同一台机器的另一个终端进入探针目录。仅需要 Python 3.10 或更高版本。

```bash
export ORBIT_MODEL=Qwen/Qwen3.8-27B-FP8
python3 probe.py --qwen --repeat 5 > probe-result.json
```

输出保存 30 次请求的预期值、实测值和耗时。程序在有错答、失败请求或耗时达到 12 秒时返回非零值。中位数和 P95 包含冷启动请求与错误，先看错误再看速度。重复同一组图片只能测试一致性和耗时。短请求关闭思考。本机默认使用 structured_outputs.choice，最多输出 20 个 token。网关模式使用停止序列、8 个 token 和本地校验，配置见 [模型接入](../../TRANSPORT.md)。

## 怎样判断效果

- 前三题使用相同指令和不同布局，按图中罐顶中心最靠右选蓝、黄、红。随后测试一次红罐应重试，两次红罐缺失应停止。答案由本地脚本评分，模型不会收到答案表。建议先确认两道缺失题都拒抓，再检查空间指代。
- 输出只有 red、blue、gold、retry 或 stop。接口测试通过也只说明模型在这些图上的选择和时延，无法单独证明机械臂抓取成功。
- 以交互体验为目标，我建议把每次决策 P95 低于 1 秒作为起点。1 到 3 秒可以在静止观察点等待。更长延迟会明显拖慢动作。12 秒是软件的超时保护。此处没有测得的 Qwen 延迟数据。
- 模型只处理离散决策。以 14 mm/s 的托盘为例，等待 1 秒就有 14 mm 位移，已超过放置验收的 10 mm 容差。实际系统将最新图像定位、速度估计和轨迹更新都留给本地控制器。

[官方模型卡](https://huggingface.co/Qwen/Qwen3.8-27B-FP8)介绍视觉输入及推理框架。[仓库文件列表](https://huggingface.co/Qwen/Qwen3.8-27B-FP8/tree/main)列出的总大小约为 30.9 GB。运行显存还受缓存、视觉编码、并发和推理引擎的影响。对单用户实验可先评估 48 GB 级别、具备原生 FP8 能力的 GPU，保留渲染和缓存空间。这个容量是工程建议，未验证为最低要求。核对 [vLLM 的 FP8 支持](https://docs.vllm.ai/en/latest/features/quantization/fp8/) 和 [结构化输出](https://docs.vllm.ai/en/latest/features/structured_outputs/)。

样图由 [Making RUA Fast](https://github.com/fast-rua/making-rua-fast) 的本机适配、[I2RT YAM](https://github.com/i2rt-robotics/i2rt) 模型和本地 MuJoCo 仿真生成。
