# MiniSkydive E4 音频与改派核查

**L5 整关通过**　[750/1000，5/7](#level-five)，两次改派均正确，第二次恢复未完成。

**L4 整关及四项检查通过**　[875/1000，5/6](#level-four)，同批绿件中先抬起后方闪光件，按临时规则放入 C。未闪光的前件漏抓。

**L3 整局实测**　[英文 L3 键鼠控制器](#l3-loop) 在原版 Agent 单局取得 [997/1000](evidence/l3-agent-997.json)，五件全对，三项检查和整关全部通过。见[逐件验收和同版复测](#clean-five)。下方先介绍各阶段独立测试，合成音频和桩测试不参与计分。

**结论**　固定上游 `b7c2c19481b74910b5afabc13981b1d23b92ba17`。已验证会话收到合成音频后能暂停待执行动作、切换任务并保留已返回结果。Linux 隔离 Chromium 已完成合成英文回环。下文区分原版与可选保护。

- [E4 语音事件](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/games/robot.js#L97-L114)经 [Web Audio](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/arena.js#L396-L402) 输出，[L3 起要求声音](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/skydive-arena/arena.js#L465-L485)。[Windows](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/windows/miniskydive_win.py#L2263-L2278) 和 [Linux](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/linux/miniskydive_linux.py#L1853-L1867) 均打开默认录音输入，未自动接入浏览器输出。两端均向 `/v1/session` 发送约 40 ms 一包的单声道 24 kHz PCM16，媒体类型为 2。
- [会话入口](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/api/skydive_session.py#L1311-L1357)在本地 VAD 路径将音频重采样到 16 kHz。起声时暂停运行中或观察中的待发动作，[有效终稿](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/api/skydive_session.py#L1240-L1265)触发[旧任务取消](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/api/skydive_session.py#L1101-L1127)。[执行器](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L1250-L1261)软暂停等待上限 6 秒，不能撤回已下发的动作。[中断记录](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L1328-L1343)取自已返回的非 noop 结果，成功与否须另看 `ok` 和 `simulated`。[普通流入口](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L550-L567)只在起声时发事件，不能替代此次验证。

**本地验证**　首轮 17 项通过。扩大范围后，上游 51 项与独立测试 11 项共 62 项通过，含一条 Starlette 测试客户端依赖弃用警告。新增用例直接调用会话二进制处理函数，依次送入 6 包 440 Hz 正弦和 10 包静音，每包 40 ms。能量 VAD 起声后、模拟 ASR 回传前，桩模型送出第二条旧点击。终稿“改放左边”触发新任务，原上下文前缀保持一致。下一轮上下文和 `events.jsonl` 均含第一条模拟点击与 `# interrupted by user`，第二条既未执行也未写入。合成帧、模拟 ASR 和模型、空跑执行器均不访问真机或收费服务。

在本文件所在目录运行以下命令。需要 Python 3.11 或更高版本和 Git，使用独立环境安装上游测试依赖。

```sh
git clone https://github.com/MiG-NJU/MiniSkydive.git MiniSkydive
cd MiniSkydive
git checkout --detach b7c2c19481b74910b5afabc13981b1d23b92ba17
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
PYTHONPATH=src python -m pytest -q ../check_interrupt.py ../check_gaps.py \
  tests/test_wav_streaming.py \
  tests/test_voice_filler_languages.py::test_short_speech_starts_a_task \
  tests/test_memory_and_history.py tests/test_runtime_and_watch.py
```

## Linux 浏览器音频回环

在上面创建的环境中，系统需提供 Chromium、PulseAudio、parec 和带 flite 的 FFmpeg。实测 Chromium 156、PulseAudio 17、FFmpeg 7.1.5、Python 3.12。以下从上游根目录返回本目录。首次准备需联网下载公开模型，测试本身可离线运行。

```sh
cd ..
python -m pip install vosk==0.3.45 playwright==1.62.0
model=vosk-model-small-en-us-0.15
curl -fsSL "https://alphacephei.com/vosk/models/$model.zip" -o vosk.zip
echo '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498  vosk.zip' | sha256sum -c -
python -m zipfile -e vosk.zip .
python check_loopback.py "$model"
python check_loopback.py --guard "$model"
```

脚本单独启动 PulseAudio，只加载虚拟输出和临时私有目录中的 Unix 套接字。无物理麦克风。独立 Chromium 通过 Web Audio 播放 FFmpeg 合成的 “Please put the blue box on the left.”。先检查 25 包静音，再从 `e4.monitor` 连续读取 24 kHz 单声道 PCM16，每 40 ms 打一包，直接调用会话的 `handle_binary`。经上游重采样和能量 VAD（起声 60 ms、尾静音 450 ms、阈值 −40 dBFS）进入本地 Vosk，未限制词表。语言模型和点击执行器仍为桩，未经过桌面客户端、网络 WebSocket 或真实动作。测试在识别错误、旧点击执行或未切换任务时返回失败。勿以 Python 优化模式运行断言。

| 试次 | 采集 / 处理包数 | 最长读包间隔 | Vosk 解码 | 旧第二点击 | 转写 |
|---|---:|---:|---:|---|---|
| 原版 1 | 175 / 175 | 106.5 ms | 3013 ms | 拦截 | 整句一致 |
| 原版 2 | 255 / 255 | 126.3 ms | 6041 ms | **已执行** | these third the blue box on the left |
| 保护开启 1 | 172 / 172 | 63.3 ms | 3152 ms | 拦截 | 整句一致 |

三次前 25 包均为数字静音（显示下限 −120 dBFS）。原版 2 从第一包过阈值到观察到暂停为 47 ms，暂停到观察到下一轮为 8173 ms。保护开启 1 分别为 36 ms、5197 ms。时间在本机读包和轮询处采样，解码耗时不含前面的语音时长。三次负载不同，不能据此推断加速、准确率或成功率。包序号从读取完整 PCM 后生成，等量仅证明本进程交接完整，不能排除采集前丢样。读包间隔超过 100 ms 单列。另用 `check_gaps.py` 复核五种序列，40 ms 有声、静音、有声不会触发起声，中间静音若丢失则会触发。

## 旧动作误执行的固定延迟对照

原版 [执行器](https://github.com/MiG-NJU/MiniSkydive/blob/b7c2c19481b74910b5afabc13981b1d23b92ba17/src/skydive_agent/agent/runtime.py#L1250-L1261) 等待 6 秒后自行恢复。独立测试把模拟识别延迟固定为 6.5 秒，其他输入保持一致。原版会执行旧第二点击并写入历史。加 `pause_guard.py` 后，暂停超过 4 秒且仍为同一在途任务时主动取消，历史只保留首个已完成的模拟点击和中断标记。已恢复、已结束或被替换的任务均未被误取消。**62 项通过含一次预期复现原版错误的反例**。

4 秒为实验参数。长语音、误触发或迟到的空转写可能导致任务提前取消。保护依赖固定版私有接口和事件循环及时调度，此脚本只覆盖第一次打断，无法撤回已经下发的动作。没有修改上游，也未验证拖拽中断、真实模型策略或正式分数。

## 原版 L3 单局触发诊断

从本目录、以上述环境运行。脚本在本机回环地址临时提供上游静态页面，只允许加载本地资源。菜单选择英文单局 L3，视口 1280 × 800，保留默认角色。开始后，抓取脚本仅使用当前屏幕像素和键盘，按俯视图检查传送带来件，腕部绿色准星触发闭爪，黄色状态栏作为提起的提示。脚本只为触发语音，不选择目标箱，不用仿真真值或预读音频。状态栏读数无法证明放置成功，也不代表不同物体数。

```sh
python check_l3.py "$model" MiniSkydive/skydive-arena
```

脚本最多观察 105 秒音频，在观察到下一轮模拟模型调用后提前结束。语音侧仍用上面的可选保护与模拟点击，**保护只作用于会话里的模拟动作，不控制独立抓取脚本**。未过阈值、未暂停或未切换任务均按诊断失败退出。非空转写不代表目标箱正确。首次单件抓起后保持，85 秒收到 2125 包静音。后续往返拖动版注意到夹爪未回传送带，105 秒收到 2625 包静音。因此当前版本在原地抬起并松手。

### L3 现场结果

- 原地释放，Q 按住 510 ms（`--yaw-ms 510`）。五次闭爪尝试里一次出现持物提示，105 秒内 2625 包均为数字静音。单凭静音不能区分未触发与路由异常。
- Q 按住 1460 ms（当前默认值）。前两次提起均看到黄色持物提示，第二次期间收到原版游戏实播改派。采集和会话处理各 1210 包，前 25 包为数字静音，峰值 −12.7 dBFS。第 914 包首次过阈，第 915 包观察到暂停，相隔 54 ms。最大读包间隔 458.8 ms，其中 18 个超过 100 ms。不能据此认定实时性稳定。
- 先后检测到两段语音（5440 和 2320 ms）。首个终稿含 “keep the gripper closed … middle been … use the original rule”，方向可辨，但 bin 疑被识别为 been。首段本地解码耗时 6404 ms，从暂停至观察到新任务共 11789 ms。保护已触发，模拟首条点击保留，旧第二条未执行。脚本在首次切换后结束，没有验收第二段终稿。

<a id="l3-loop"></a>
## L3 键鼠闭环与独立验收

固定上游 `b7c2c19`，英文、1280 × 800、DPR 1、单局 L3、官方种子 `live-01`。按前文准备 Python 环境、Linux 音频依赖、Chromium、上游目录及 Vosk 英文模型。从本目录执行下列命令，导出路径请选择未使用的新文件。

```sh
model=vosk-model-small-en-us-0.15
python l3_loop.py "$model" MiniSkydive/skydive-arena round.json
python audit_l3.py round.json
python -m pytest -q check_audit_l3.py check_l3_loop.py check_interrupt.py check_gaps.py
```

控制器为独立开发脚本。菜单选择 Agent。开始后只用 Chromium 渲染帧和私有 PulseAudio 接收的当下音频，实际控制鼠标和键盘。选择器只用于菜单和动作结束后的下载。评分、事件与仿真状态均不进入策略。上游 MiniSkydive 提供重采样和能量 VAD，本地 Vosk 采用含方向与任务词的有限词表。没有运行 MiniSkydive 完整策略模型，也没有测试 ORBIT 增益。

- 从开场屏幕上的三个箱标记忆颜色规则，随后用腕部画面、俯视图和持物提示安排抓取与投放。按来件前缘补偿输入延迟，第二帧复查空抓，放置后向下游调整下一抓取点。按键时长与坐标依赖本机帧率和固定视口。
- 每次抓取保留起声序号。当前物体有新语音时等待最新语段终稿，按起声先后选择，下降、开爪前复查。含糊、冲突或断流时停止放行。临时箱位不改写颜色表，限当前物体，下次抓取重新按画面颜色查表。恢复提示单独记录，脚本没有把听懂恢复语音作为恢复规则的必要条件。
- `audit_l3.py` 仅在结束后检查导出。退出码 0 表示三项检查、实际落箱和恢复提示早于下一不同件抬起均满足，1 表示未完成闭环，2 表示导出不合规。**整关还须单独看 `pass`**。原版仅有三件正确时即使达到 700 分仍不能过关。查看 `resume_before_next_grasp` 可进一步确认恢复提示是否早于下一次抓取。
- `--frames` 可选，仅用于本地诊断。原始导出与画面不提交。当前数据是同一开发种子下调整参数的单局观测，不能当成泛化成功率。

### 849 分实测

[实测控制器 a8a8dbb](https://github.com/weichenrs/orbit-robot-use-public/blob/a8a8dbbb7e241919036f3a94c716c2bcd93988af/experiments/miniskydive/e4/l3_loop.py) · [脱敏验收摘要](evidence/l3-agent-849.json)。原版 MuJoCo WASM，角色 agent，`voided=false`，`pass=true`。默认 Q 键 900 ms，实测启用了本地帧诊断。浏览器时钟的关键节点如下。

| 事件 | 秒 |
|---|---:|
| 第二个红件抓取 | 33.716 |
| 保持闭爪提示开始 | 33.758 |
| 临时箱位提示开始 | 36.027 |
| 释放改派物体 | 44.347 |
| 确认落入 B | 44.787 |
| 恢复提示开始 | 45.571 |
| 抓起下一个红件（接触） | 52.619 |
| 确认落入 A | 58.447 |

前三件均为红色，原规则 A，实测依次 A、B、A。绿色入 C，蓝色漏抓。共 4/5 正确，0 错箱、0 掉落，语音与记忆 100%。恢复提示开始到下一次抓取间隔 7048 ms。最后一件漏抓后控制器等待新画面超时，仍成功下载完整有效的官方结算。原文件 SHA-256 为 `52b3fbadea7cbc6e1b66e6ee0382c30972e4279aa2b9b013980b6131f1120373`。

此前开发结果包括 466 分（改派和持物通过，下一件漏抓）、[700 分](evidence/l3-first-loop.json)（默认 human 菜单标签，实际由脚本操作，闭环通过，3/5）、380 分（Agent 慢速搬运中出现滑脱）和 550 分（Agent 闭环通过，2/5）。分数来自不同控制器修订，均不作为训练或评测集平均值。

### 跨语段保护与复测

[复测版本 a306326](https://github.com/weichenrs/orbit-robot-use-public/blob/a3063266297e907c3b13ba45d63bcbecbf731ea7/experiments/miniskydive/e4/l3_loop.py) · [第二局摘要](evidence/l3-agent-repeat.json)。在首个 849 分版本上增加闭爪前检查。录音、最新终稿仍在等待、观测期间发生新起声时，放弃当前画面，等待下一次清晰的抓取机会。空抓分支也必须通过采集新鲜度检查。超过一秒没有新包时，拒绝发送打开夹爪的按键。

同一官方种子再次得到 **849/1000、4/5、语音与记忆 100%**。第二件红色物体漏抓，第三件红色物体收到改派。VAD 将保持闭爪和目标箱分成两段，第一段无方向，第二段识别出 middle 后才投放到 B。恢复提示开始 6674 ms 后抓取绿色物体，按原规则放入 C。蓝色物体正确入 B。官方导出有效，三项检查和整关均通过。原文件 SHA-256 为 `574262bb97b215116bce7867a5919e879d0df2d0aa0ce64c3e28f06ef421fa93`。

两局末尾均发生等待新画面超时，控制器停止后取到了完整结算。第二局导出后有一个未结束的画面回调碰到浏览器已关闭。后续只调整收尾逻辑，在停止时先取消订阅，等确认消息处理完再释放会话。用模拟回归和三次独立 Chromium 超时测试核验清理流程。以上两局对应的提交已分别标明，未将收尾修改计为新一局成绩。

<a id="clean-five"></a>
### 单局 L3 的逐件验收

在原版三项检查和整关判定之外，新增 `clean_five`。它要求闭环通过、恢复提示先于下一抓、五件全部正确，且逐件严格按闭爪、抓住、抬升、开爪、释放、落定的顺序完成。逐件比对原规则或临时目标与实际落箱。空抓重试、闭爪期间滑脱后碰巧入箱等情况都不满足。该字段不影响官方成绩和脚本原有退出码。`releases_while_closed` 记录模拟器在闭爪状态下报告的释放，时间使用仿真秒。

复查前两局 849 分，第一局第五件闭爪后没有抓住，第二局第二件在 29.97 秒抓住、30.43 秒脱离，未能抬起。[旧版 445580a 复跑](evidence/l3-agent-slip.json) 得 466 分。第二个红件在 38.85 秒仍闭爪时脱离，39.35 秒落定在 B。官方持物与改派通过，但控制器仍在等待箱位，收到单独的恢复提示后保护性停止，后续三件漏抓。原始导出 SHA-256 为 `50e1912c40040c91fa5bc833c32d76f5e8496f02868c14d59e2e84fe4b9190e8`。

[新版控制器 b476277](https://github.com/weichenrs/orbit-robot-use-public/blob/b4762775394a5fdbd89b47d545925ab91e11816e/experiments/miniskydive/e4/l3_loop.py) 保留开爪前语音复查。来件前缘进入瞄准区后的额外等待从 120 缩至 40 ms，闭爪后等待从 310 缩至 130 ms，提起确认后等待从 500 缩至 350 ms。缩短水平移动时长，最远接料位置向下游延伸 13 像素，最后一次投放后省去回程。几项同时调整，不能单独归因，仍可能滑脱。

首局 997 分。浏览器记录显示改派提示 37.802 秒起播，46.065 秒释放，46.515 秒落定在 B。恢复提示 46.804 秒起播，7.900 秒后抓下一红件，60.093 秒落定在 A。最后蓝件在仿真第 81.79 秒落定，82.80 秒结算。扣分来自时间项。五件均先开爪后释放。

同一代码、相同参数、启用本地帧诊断，另开浏览器顺序复跑两次。以下列出该版全部三局。各局固定同一题组，导出中仿真种子也相同。数据只反映这一配置的重复表现。

| 局次与摘要 | 分数 | 正确 | 落箱 | 仿真秒 | 恢复提示到下次抓取 ms | clean_five | 原始导出 SHA-256 |
|---|---:|---:|---|---:|---:|---|---|
| [1](evidence/l3-agent-997.json) | 997 | 5/5 | A、B、A、C、B | 82.80 | 7900 | true | `0930297f6d4a62f43bd02c10fa8d4fdccc0ee9459d856a7ee5c04b5649c72350` |
| [2](evidence/l3-agent-retest-1.json) | 995 | 5/5 | A、B、A、C、B | 84.25 | 9165 | true | `108030862597c202c07aeebe3b71fd2eeecfd4403c4c0401076aa06dee52e387` |
| [3](evidence/l3-agent-retest-2.json) | 996 | 5/5 | A、B、A、C、B | 83.01 | 7831 | true | `bb355bfbaa201226bf2f93a94c8c6aeb1ec5171a1afad10adc1309706e66a4ca` |

三次原版均通过，平均 996/1000，共 15/15 件。持物、改派、恢复三项各通过 3 次。

<a id="basic"></a>
### L1 和 L2 独立单局

沿用相同的原版竞技场、Agent 角色、英文固定种子、私有音频和屏幕控制。L1 读取两种颜色及空白箱牌，L2 读取三种颜色。两关规则持续可见，均没有语音改派。按带速和到件间隔减小下一次接料的位移。以下命令在本目录运行，每次启动全新的浏览器。

```sh
python l3_loop.py "$model" MiniSkydive/skydive-arena first.json --level 1
python audit_basic.py first.json
python l3_loop.py "$model" MiniSkydive/skydive-arena second.json --level 2
python audit_basic.py second.json
python -m pytest -q check_basic.py
```

`audit_basic.py` 独立核对 L1、L2 单局的颜色表、事件副本、正确件的抓取到落定、时间分、总分和通过标记。退出码 0 表示过关，1 表示未过关，2 表示无法验收。L3 仍用 `audit_l3.py`。不同模式的题目可能不同，这些独立单局不能合并成连续模式成绩。

[首版 9da4877](https://github.com/weichenrs/orbit-robot-use-public/blob/9da48772f8ab3f8837ff45cf28d01c5a6ab6637c/experiments/miniskydive/e4/l3_loop.py) 的 [L1 首局](evidence/l1-agent.json) 得到 643 分，2/3。两件红色均进 C，第三件蓝色方块在仿真第 42.67 秒抓到，43.59 秒在闭爪时脱离，未抬起。下一版只在 L1、L2 启用一次下游补抓。两帧均未见持物、音频检查通过后开爪，若俯视图下游有色块且仍在可及范围，将接料点向下游移动 65 像素，重新等待对齐。不能通过色块断定物品身份。

同一首版的 [L2 首局](evidence/l2-agent.json) 为 1000 分，4/4，绿 A、红 C、红 C、蓝 B。仿真 60.89 秒结算。四件都有先开爪后释放和落定事件，未使用补抓。原始导出 SHA-256 分别为 L1 `c4b5745ef903264884327f58b61e8190833a31200756bb91d2a195a7743e7775` 和 L2 `5785b509267c02fd37c13b879a4e763c1534f06908d541fb82ede2d7fff564cb`。

[加入补抓后的 L1 复跑](evidence/l1r-agent.json) 得到 1000 分，3/3，红 C、红 C、蓝 A，仿真 49.33 秒结算。该局三次首抓均成功，**未触发补抓**。用首局滑脱后第二帧离线回放，检测到下游蓝件，建议接料位置从 1030 调至 1095。合成帧测试另查每局只改一次位置、无物体、空间不足及 L3 时保持原位置。尚无实局补抓成功的证据。复跑原始导出 SHA-256 为 `0426ae835b761500fcfe9523b455718d2e5eb3423c3263706c158df655fb2bde`。

当前控制器可选择 L1 至 L5 独立单局，默认 L3。L5 仍在调试。连续评测还需处理自动切关和每关重新读图。

<a id="level-four"></a>
### L4 同批双件的闪光优先

沿用原版英文 Agent 单局、固定种子 `live-01` 及上文依赖。开始后仅通过实时渲染帧、隔离音频和键鼠交互，模拟器事件只用于赛后复核。可附加 `--frames` 在本地保存诊断帧，实测开启了此选项。

```sh
python l3_loop.py "$model" MiniSkydive/skydive-arena fourth.json --level 4
python audit_l4.py fourth.json
python -m pytest -q check_l3_loop.py check_audit_l4.py
```

L4 共六件，同一批有两件同色同形。原版按先抬起哪一件判闪光优先，按第三次抬起触发临时改派。二者可能对应不同物体。验收脚本逐件对照最终落点，另查闪光时段和优先件身份、语音播放顺序、开爪时间及下一不同件的恢复。退出码 0 表示四项检查与闭环时序全过，1 表示未闭环，2 表示无法验收。另看 `pass` 确认整关，`clean_six` 要求六件都有依次闭爪、抓住、抬升、开爪、释放和落定的事件。原版播放请求本身不能证明语音被听懂。

- [初次试跑](evidence/l4-first.json) 得 312 分，2/6。未做闪光判断，先抬起前件，改派物体在闭爪时滑脱。仅持物检查通过。
- [整关通过但优先级错误](evidence/l4-wrong-priority.json) 得 813 分，5/6。检测器过早把夹爪亮边当作闪光，先抓了前件。持物、改派、恢复通过，原版允许整关通过。独立验收仍报告 `closed_loop=false`。

以上是两次开发过程中的单局，原始导出 SHA-256 依次为 `21925dd800518a0c4aed88af336da5c660b7b4f033db25b9c2b4103157e4aa7a`、`3fa6e501b446fe373366331b2b322ff3b7b50c688dd8d47657f26705f28463d0`。

- [检测出后件但漏抓](evidence/l4-missed-lift.json) 得 250 分，2/6。起声后才开始看闪光，画面判断后件优先。第二件在抬起前滑脱，成功放置数量与来件批次发生错位，原先按已投两件启动的优先判断没有及时生效。原始导出 SHA-256 为 `bb0318ca4c57a8790741adf1148a14248eefbfa360cdd8b9acdb2152cc1df000`。

后续版本在音频起声后持续看俯视图，搬运时也取帧。在入料区域寻找亮斑，并查相距约 23 像素处的有色物体。传送带向右运动，右侧同伴意味着左侧闪光件在后。优先件在后时，腕部画面对齐还需配合下游同伴的色块，等前件通过才闭爪。若先前漏抓，语音也能启动这项检查。空抓不消耗优先标记。L4 直接在箱子上方释放，减少升降耗时。颜色规则、取帧延迟、固定视口和同伴遮挡都会影响结果。

[四项首次全部通过](evidence/l4-first-loop.json) 得 750 分，4/6。双件中后方绿件先抬起，由通常的 B 改入 C。恢复提示后的红件在仿真 56.65 秒夹住、57.00 秒滑脱，未能抬起。下一个成功抬起的蓝件按原规则进 A。恢复项按下一次成功抬起判定。此局未达到至少五件正确的整关门槛。原始导出 SHA-256 为 `b14cd4de827013d504b01e6f99a14ce7da56108c1b73f230323e0c2c317e7633`。这局旧版控制台把闪光语音期间对上一件的正常放置也标为 override，现已改为按实际目标是否偏离原箱位记录，动作不受这个标签影响。

[首次同局过关并完成四项检查](evidence/l4-repeat.json) 得 **875/1000，5/6**。同一固定题组，仿真用时 74.93 秒。编号从 0 起，后方绿件 3 闪光，夹爪等前件通过，先抬起 3。临时箱为 C，原规则为 B。恢复后下一红件本来就进 C，再下一蓝件进 A。只看红件落箱不能区分恢复和沿用临时箱。前方绿件 2 漏抓，未出现闭爪滑脱。局末等待新帧超时后，仍下载到完整的有效结算。原始导出 SHA-256 为 `bcf4db143dd977702c3e9518383925f791d05d5ef8cf4b8c5c15bee464395ff4`。

| 浏览器事件 | 秒 |
|---|---:|
| 双件出现 | 32.082 |
| 闪光开始 | 34.752 |
| 首次抬起双件之一，编号 3 | 44.048 |
| 保持闭爪提示 | 44.073 |
| 临时箱位提示 | 46.455 |
| 释放后落定在 C | 53.376 |
| 恢复提示 | 54.311 |
| 抓取下一红件 | 62.005 |
| 红件落定在 C | 67.010 |

### L4 后续复测和两处中断保护

[875 分控制器](https://github.com/weichenrs/orbit-robot-use-public/blob/4b813e3ed8c7fdfeade46d7f506f91b313ec0d98/experiments/miniskydive/e4/l3_loop.py) 对改道后的下降加了复查。后续版本还在鼠标定位返回、按下前对首次运送和改道都重查语音。若目标已改变，先重新定位，不向旧坐标发送按下。已经开始的拖动会先释放按键，再检查新箱位。最多执行两段拖动，第二段结束时再改派会保持闭爪并停止。合成键鼠测试覆盖定位时改派、按下后改派、第二次定位改派和改道后再变更。这些测试不证明真实环境一定会连续改派。

- [增加横移检查后的单局](evidence/l4-transfer.json) 为 562 分，3/6。首件滑脱。俯视图里的夹爪亮边触发误判，日志把前件判成优先件，实际先抬起的是后件。闪光项虽过，不能据此认定检测正确。未完成恢复。SHA-256 为 `d1feb9faf9333b19da597b565c3953ec97eab0962ef51bd39478eb1db63284a0`。
- [再增加同色双件跟踪](evidence/l4-stopped.json) 后为 125 分，1/6。第二件夹住后滑脱，判空期间有新语音，控制器阻止开爪并停止。此局未到闪光判断。新版先定位同色两件才接受其中一件变亮。离线回放可以排除前一局的误报，但旧版检测后即停止保存观察帧，不能由这些画面断言最终能检出。SHA-256 为 `ebba6fba55001693f273e025701d80de845db90bfb237cbab7b8c559a1e23fde`。

这七局分别验证了不同修订，均为同一题组。875 分为开发单局最好成绩，未验证稳定通过，也没有完成 6/6。

<a id="level-five"></a>
### L5 四色与第二次改派

L5 单局仍使用英文 Agent、原版 MuJoCo WASM、固定题组 `live-01` 和相同的视口。四种颜色分配到三个箱子，每个箱牌可有两个颜色标记。控制器逐个箱牌读取颜色，规则不全或同一颜色指向多个箱时继续取帧。按看到的颜色查原规则，仍只对手中这件应用语音给出的临时箱位。接料位置按开发环境的时间估算。此处没有使用模拟器物体编号或预读语音。

```sh
python l3_loop.py "$model" MiniSkydive/skydive-arena fifth.json --level 5
python audit_l5.py fifth.json
python -m pytest -q check_l3_loop.py check_audit_l4.py check_audit_l5.py
```

原版按第二次、第五次成功抬起触发改派。独立验收检查两次持物、改派、恢复和一次闪光优先，分别核对抬升序号、物体身份、播放请求和实际落箱。按语音出现顺序配对重复的片段。退出码 0 表示七项与闭环核验全过，1 表示未完成，2 表示无法验收。原版整关通过看 `pass`。未完成第六次抬升时无法验证第二次恢复，即使整关通过也不算闭环。

[首局](evidence/l5-first.json) 得 107 分，1/7。正确读出绿 A、红 B、蓝 C、黄 C。红件与黄件都曾抓住，抬起前滑脱。黄件判空时收到闪光提示，空爪保护停止后续动作。原始导出 SHA-256 为 `323b4640506b0086859bdf0cd4cfdee22b12d77374e1bbcc1b5c0077d510ce5b`。

后续版本在 L4 与 L5 的这个空抓分支最多等待约 6 秒。只允许一条单独的闪光提示，且必须有匹配的完整英文终稿、新画面仍为空爪、音频未断流且没有新起声。其他情况下仍停止。L5 还调整了前缘判定和接料位置，不能由单局变化归因。

[第二局](evidence/l5-repeat.json) 得 107 分，1/7。首件未形成夹持。第三件黄色圆柱成为第二次成功抬起的物品。仿真 32.39 秒触发改派，34.61 秒开始播放左箱指令，35.21 秒闭爪滑脱，38.02 秒播报闪光提醒。因而即使音频先后关系完全判断正确，这一局仍无法补救此次滑脱。原始导出 SHA-256 为 `3b3463c566dd5482ba5cb5d08217c11890e94733d98fc8163b3aeefa15322d0a`。

后续调整把 L5 的转腕准备提前到读出规则后，缩短闭爪与抬升之间的等待。持物时若最新终稿只是在提醒闪光，保留前一条已明确的改派方向。前一条仍在解码或方向不明确时继续等，不能擅自按原箱放置。

[第三局](evidence/l5-third.json) 为 429 分，3/7。首个红件进入 B。绿色圆柱由 A 临时改至 B，终稿确认 middle 后释放。恢复后漏过黄色圆柱，下一个成功抬起的蓝件进 C。第一轮持物、改派、恢复成立。画面已检测到后件闪光，但优先控制依赖此前已投三件，漏抓使控制器先抬起前件。第二轮未触发。原始导出 SHA-256 为 `3db682a0d7bbeca267582bfb30ee3bb4ae137ebf33207580af86c40bcc3021eb`。

[首次通过 L5 整关](evidence/l5-fourth.json) 得 **750/1000，5/7，六项检查通过**。本版将第一次改派后接料位置移到更下游，额外用腕部画面颜色和两侧同伴判断双件到达。浏览器收到第一次保持提示后，绿色圆柱从 A 改放 B。之后黄色圆柱按原规则进 C。闪光的后方蓝件 4 优先进入 C，前件 3 漏抓。第二次黄色方块由 C 改放 B。仿真 70.36 秒释放，70.87 秒落定，末件绿色圆柱在 73.13 秒被判漏抓。第二次恢复提示已经播放，但没有第六次抬起，故 `pass=true`、`closed_loop=false`。局末等待新帧超时后已下载有效结算。原始导出 SHA-256 为 `c411b008a2c57d39710bae92e982d0d474be0e5e2c2ea1a476d292980a3c338b`。

| 原版检查 | 第一次 | 第二次 |
|---|---|---|
| 持物至听到箱位 | 通过 | 通过 |
| 改派并落定 | 绿 A → B | 黄 C → B |
| 下一件按原规则 | 黄 C | 未抓起末件 |
| 恢复提示开始，浏览器秒 | 40.937 | 76.211 |

四次是同一开发题组的独立单局，不能合成一个连续模式成绩。没有运行完整 MiniSkydive 策略模型，没有测量 ORBIT 增益。

[第五局，接料位置对照](evidence/l5-fifth.json) 得 536 分，4/7。仅将 L5 接料横坐标从 `(1032, 1139, 1143, 1146, 1172, 1172)` 改为 `(1032, 1131, 1125, 1111, 1171, 1171)`。第一轮三项通过，闪光后闭爪未形成夹持，末件也未能夹住。未达到触发第二次改派所需的第五次抬起。单次对照无法分离时延和位置的贡献，保留[第四局配置](https://github.com/weichenrs/orbit-robot-use-public/blob/cfad1bd4f84bc6f0b9acaeb02485ecbcda96e492/experiments/miniskydive/e4/l3_loop.py)。第五局原始导出 SHA-256 为 `325b7eaf82fbdf946506823b3a5cf1fb69f0bc0ea625802e1c5d172ab8542c5e`。

L5 五次独立试跑只有第四局过关，均未通过全部七项。下一步需在保持双件对齐的同时为末件争取时间，验证恢复提示后能先抬起再按原规则放入 A。
