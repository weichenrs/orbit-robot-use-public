# MiniSkydive E4 音频与改派核查

**结论**　固定上游 `b7c2c19481b74910b5afabc13981b1d23b92ba17`。已验证会话收到合成音频后能暂停待执行动作、切换任务并保留已返回结果。浏览器声音进入代理的系统回环仍待实测。

- [E4 语音事件](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/games/robot.js#L97-L114)经 [Web Audio](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/arena.js#L396-L402) 输出，[L3 起要求声音](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/arena.js#L465-L485)。[Windows](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/windows/miniskydive_win.py#L2263-L2278) 和 [Linux](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/linux/miniskydive_linux.py#L1853-L1867) 均打开默认录音输入，未自动接入浏览器输出。两端均向 `/v1/session` 发送约 40 ms 一包的单声道 24 kHz PCM16，媒体类型为 2。
- [会话入口](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/api/skydive_session.py#L1311-L1357)在本地 VAD 路径将音频重采样到 16 kHz。起声时暂停运行中或观察中的待发动作，[有效终稿](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/api/skydive_session.py#L1240-L1265)触发[旧任务取消](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/api/skydive_session.py#L1101-L1127)。[执行器](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L1250-L1261)软暂停等待上限 6 秒，不能撤回已下发的动作。[中断记录](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L1328-L1343)取自已返回的非 noop 结果，成功与否须另看 `ok` 和 `simulated`。[普通流入口](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L550-L567)只在起声时发事件，不能替代此次验证。

**本地验证**　首轮 17 项通过。扩大范围后，上游 51 项与新增 `check_interrupt.py` 共 52 项通过，含一条 Starlette 测试客户端依赖弃用警告。新增用例直接调用会话二进制处理函数，依次送入 6 包 440 Hz 正弦和 10 包静音，每包 40 ms。能量 VAD 起声后、模拟 ASR 回传前，桩模型送出第二条旧点击。终稿“改放左边”触发新任务，原上下文前缀保持一致。下一轮上下文和 `events.jsonl` 均含第一条模拟点击与 `# interrupted by user`，第二条既未执行也未写入。合成帧、模拟 ASR 和模型、空跑执行器均不访问真机或收费服务。

在本文件所在目录运行以下命令。需要 Python 3.11 或更高版本和 Git，使用独立环境安装上游测试依赖。

```sh
git clone https://github.com/MiG-NJU/MiniSkydive.git MiniSkydive
cd MiniSkydive
git checkout --detach b7c2c19481b74910b5afabc13981b1d23b92ba17
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
PYTHONPATH=src python -m pytest -q ../check_interrupt.py \
  tests/test_wav_streaming.py \
  tests/test_voice_filler_languages.py::test_short_speech_starts_a_task \
  tests/test_memory_and_history.py tests/test_runtime_and_watch.py
```

**下一步零费用验证**　先在隔离桌面仅让浏览器输出至专用虚拟设备。Linux 取 PipeWire 或 PulseAudio 的 monitor，Windows 取虚拟录音端或另接 WASAPI loopback。用合成音做有声和静音对照，关闭麦克风与 TTS，核对接收包序号、能量和起声时间。再跑 E4 L3，使用本地 ASR 与空跑执行器，对齐起声、终稿、旧动作停止及新动作时间。策略只接收当前及过去的屏幕和实播声音，禁用 DOM、预读音轨和仿真真值。未验证系统回环、真实听辨、端到端延迟、在途拖拽安全或 E4 得分。
