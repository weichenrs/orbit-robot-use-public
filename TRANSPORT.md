# 模型接入与离线测试

`planner.choose`、`instance_lab.select` 和 `planner.choose_option` 共用一个单选请求实现。模型只接收本次仿真 JPEG、任务文字和允许选项。使用真实服务时只传允许外发的仿真材料。网关需要支持 OpenAI 风格的图文 chat completions、`chat_template_kwargs.enable_thinking=false` 和非流式回复。

## 启动前选定后端

- 省略 `ORBIT_BASE` 时沿用本机 vLLM，地址为 `http://127.0.0.1:8000/v1`，请求带 `structured_outputs.choice`。本机调用不读取环境中的密钥。
- 设置 `ORBIT_BASE` 后启用网关模式。填写含路径前缀的 API 根地址，程序只追加 `/chat/completions`。不允许 URL 携带用户信息、查询参数或片段。网关模式将允许列表写入提示词，并设置 `max_tokens=8` 和换行停止序列，适合编号和短词。每次只发一个请求，不自动换后端、重试或缓存。
- 模型名由 `ORBIT_MODEL` 指定，启动时读取。带鉴权的服务通过进程环境注入 `ORBIT_API_KEY`，以 Bearer 方式发送。请使用 HTTPS，HTTP 明文连接无法保护内容和凭据。服务不会自动跟随重定向。禁止将真实密钥、内部地址或非公开材料提交到仓库。

下面的地址和模型名是占位符。先替换成可用配置，再进行模型测试。

```bash
export ORBIT_BASE=https://gateway.example.org/proxy/v1
export ORBIT_MODEL=your-vision-model
python probe.py --qwen --repeat 2
python instance_lab.py numbered-01 --qwen
```

`instance_lab.py` 不加 `--qwen` 时保持离线。旧接口显式指定非 8000 端口时只使用对应的本机端口，以免测试误发到环境网关。要使用远端非标准端口，请在 API 根地址中写端口。

## 程序调用

`choose` 和 `select` 保留原有位置参数。新关键字参数为 `base_url`、`key`、`transport` 和 `timeout`。显式 `base_url` 覆盖环境地址，并且只使用显式传入的 `key`。自定义 `transport(payload)` 优先级最高，接收短词模式的请求字典，自行处理传输与鉴权，返回已解码的字典。请求体不含 HTTP 认证头。

```python
from pathlib import Path
from planner import choose_option

def scripted(payload):
    return {"choices": [{"finish_reason": "stop", "message": {"content": "2"}}]}

answer = choose_option(Path("samples/0.jpg").read_bytes(), "从三个编号中选择一个",
                       ["1", "2", "3", "stop"], transport=scripted)
assert answer == "2"
```

响应必须恰好一项、`finish_reason` 为 `stop`，内容去除首尾空白后完整匹配一个允许值。截断、多个答案、解释性文本和非法编号均报错。合法的 `stop` 表示主动弃权。默认超时 12 秒，HTTP 套接字按单次等待限制，超出总预算的返回值也会被拒绝。注入的可调用对象须自行处理阻塞和取消。

本机验证使用 `python -m unittest -v test_transport test_instance_lab`。这些测试只验证模拟响应和接口协议。接入真实模型后须另行记录正确率、弃权率和延迟。
