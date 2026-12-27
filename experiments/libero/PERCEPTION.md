# 独立感知能否帮助模型选对物体

[返回实验入口](README.md) · [公司端复测卡](COMPANY.md)

本轮用于筛查模型是否能选到要操作的物体。原有首帧定位在叠碗上两次未命中。本轮沿用 [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO/tree/8f1084e3132a39270c3a13ebe37270a43ece2a01) Spatial 03、06，另用每题初态下标 4、5、6、7。全部 8 个初态在读出模型结果前固定。无抓取和搬运，不混入普通组与复查组的完整任务成绩。

## 最小对照

两组均读取原始英文任务、同一主视角和腕部图、同一机器人状态。每个初态使用两次互不含历史的请求，交替先后顺序。free 输出主视角归一化像素，choice 接收候选表，自行选择编号或放弃。选中编号后直接取检测框中心。两组均只允许一次回答。选择模式额外提供类别、框、编号，提示与输出空间也有变化。它检验的是整套候选接口，无法单独归因于检测器。

候选由 [RT-DETR R18vd](https://huggingface.co/onnx-community/rtdetr_r18vd/tree/f2bee7444f4c29003df7e9ef07c4c1c6632eca6f) 从主相机 RGB 产生。检测器不读取原始任务、实例名、深度或裁判。按 [上游预处理](https://huggingface.co/onnx-community/rtdetr_r18vd/blob/f2bee7444f4c29003df7e9ef07c4c1c6632eca6f/preprocessor_config.json) 双线性缩放至 640 × 640 并除以 255。每个 query 取最高类别，sigmoid 分数至少 0.25，最多保留前 12 个，再按框中心从左向右编号。没有指定目标类别、示范或手工坐标。分数不传给 VLM。

离线评测重新加载同一初态并核对双摄 RGB 和状态哈希。只在此时读取目标实例与分割。命中表示点落在指定目标的可见掩膜中。target_center_available 表示至少一个候选框的中心落在目标上。没有可选中心可能来自漏检或框偏移。same_class_other 表示点到同类干扰物，unknown 表示无可用几何标签，missing 表示无有效选择或放弃。中心点与可抓位置是两个不同指标。

## 本机实测

与[闭环基线](RESULTS.md)相同的 Qwen3-VL-8B-Instruct、量化、llama.cpp 和 Vulkan 设置。检测器为 ONNX Runtime DirectML 1.23.0，性能记录有 4224 次 DirectML 节点执行、72 次 CPU 节点执行（Concat、Gather、Unsqueeze、Slice）。次数不代表耗时比例。首次两组共 16 次调用，随后追加 8 次隐藏类别名的诊断。[逐例结果](perception.csv)

| Spatial | 有目标中心 | 自由报点 | 带类别选框 | 隐藏类别选框 |
|---|---:|---:|---:|---:|
| 03 桌面取碗 | 4/4 | 4/4 | 4/4 | 4/4 |
| 06 从烤盅上取碗 | 3/4 | 0/4 | 0/4 | 0/4 |
| 合计 | 7/8 | 4/8 | 4/8 | 4/8 |
| 服务返回的总令牌 | — | 17629 | 19777 | 19387 |

带类别选框相对自由报点救回 0 次，损失 0 次。桌面任务三种输入都能选对。叠碗任务自由报点有 1 次点到另一只碗，3 次落到其他位置。候选组 4 次都选了另一只碗。06 的下标 5 没有合适中心，4 和 6 命中目标的候选标为 cup，7 标为 bowl。只允许选框中心会让其中 1 个样例没有正确选项。

发现错误标签后，追加隐藏类别组。复用同一批双摄图、任务、框、顺序和提示，删去候选表的 label 字段，无历史地重新请求。8 次所选编号均无变化。这个小样本没有显示删标签带来改善，无法据此区分空间关系理解、候选与图像对应、位置偏好等可能原因。追加组已经参考前两组结果，按探索性诊断解释。

两轮离线复核在采集环境中均通过，8 例状态与双摄画面一致。另一次换渲染环境的复核在首例就因 3 个颜色通道值相差 1 停止。保留严格校验，跨环境遇到此类差异时请在原环境重放并注明。

## 在其他机器上复跑

先按 README 准备专用 Python 环境、原版 LIBERO 和已获准的模型服务。安装与平台对应的 ONNX Runtime，避免在同一环境同时装多个 ONNX Runtime 包。Windows 使用 DirectML，Linux 的 CUDA 路线需自行验证驱动与运行库。程序检查执行提供程序并读取性能记录，未检测到请求的 GPU 节点会报错。少量辅助算子可能由其他后端执行。

Windows 示例，在实验目录的已激活虚拟环境运行。只需另下载两个上游文件，代码会核对 SHA-256。没有推送权重或原图。

~~~powershell
python -m pip install onnxruntime-directml==1.23.0
New-Item -ItemType Directory -Force -Path .local/detector
$source = "https://huggingface.co/onnx-community/rtdetr_r18vd/resolve/f2bee7444f4c29003df7e9ef07c4c1c6632eca6f"
curl.exe -fL --retry 2 -o .local/detector/config.json "$source/config.json"
curl.exe -fL --retry 2 -o .local/detector/model.onnx "$source/onnx/model.onnx"
python candidates.py capture runs/q38-perception
python candidates.py detect runs/q38-perception --weights .local/detector --provider DmlExecutionProvider
python candidates.py ask runs/q38-perception --profile vllm
python score_candidates.py runs/q38-perception
~~~

Linux 若已有可用的 CUDA 版 ONNX Runtime，下面是同一实验的替代命令，尚未在 Linux 实测。用受批准的下载渠道取得同一提交的两个文件，放到 .local/detector 下。先在相同环境确认 CUDAExecutionProvider 可用。若使用 DeepSeek，将两次请求命令的 profile 换为 deepseek，另用新目录并核对模型配置。

~~~sh
python -c "import onnxruntime as ort; print(ort.get_available_providers())"
python candidates.py capture runs/q38-perception
python candidates.py detect runs/q38-perception --weights .local/detector --provider CUDAExecutionProvider
python candidates.py ask runs/q38-perception --profile vllm
python score_candidates.py runs/q38-perception
~~~

以上仅 ask 请求 VLM，共 16 次，可能计费。每次使用全新目录，不跨模型复用响应。先查看 providers.json，再查看 comparison.csv。严禁把离线标签送回任一模型。更换基模时另记录实际服务与版本、模板、令牌和 GPU；统计全体初态和按任务分组的原始分母。预检、定位、短试、闭环加可选感知对照每模型共至多 207 次请求。

如需复测隐藏类别的追加诊断，保留上一步完整目录和同一模型配置，以下命令额外调用 8 次，累计上限为 215 次。仅重新读取图片、初始机器人状态、任务与检测框，不读取判分表。新结果写入 ablation.csv，保留 comparison.csv。

~~~sh
python candidates.py unlabelled runs/q38-perception --profile vllm
python score_candidates.py runs/q38-perception
~~~
