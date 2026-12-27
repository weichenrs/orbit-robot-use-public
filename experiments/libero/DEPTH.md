# 深度抓取模型会不会把点移到别的物体上

[返回实验入口](README.md) · [上游 GG-CNN](https://github.com/dougsm/ggcnn) · [逐例记录](depth.csv)

## 决策

**暂不把这条路径接入默认控制。** 在 [A2](FOLLOWUP.md) 的 20 张主图深度上，把 VLM 的点向邻近的高抓取评分像素移动，没能提高指定实例命中率。此处只评估目标保留，不能推断实际抓取成功率。抓取中心也可能位于两侧接触面之间的空隙。

| 首帧输入 | 原命中 | 移动后命中 | 由错转对 / 由对转错 | 三维位移中位数 |
|---|---:|---:|---:|---:|
| 单主图 | 14/20 | 14/20 | 1 / 1 | 39.0 mm |
| 标记用途的双摄 | 15/20 | 11/20 | 0 / 4 | 38.6 mm |

这是对既有数据的探索性分析。两行共用场景。选取 A2 中表现较好的两类输入，未追加 VLM 请求。全部原始命中状态与 A2 一致。单主图 02 下标 11 由错转对，09 下标 11 由对转错。标记双摄在 04、08、09、10 各损失一例。很多位移接近搜索半径，局部最高分可能在邻近几何边缘。不能把输出值当作校准概率。

## 方法与限制

1. 选用有公开 Cornell 权重且可单独读取 state dict 的 [GG-CNN2](https://github.com/dougsm/ggcnn/releases/tag/v0.1)。对比过 [Contact-GraspNet](https://github.com/NVlabs/contact_graspnet)，其公开实现依赖另一套 TensorFlow 与 CUDA 环境，本机未对它进行推理。
2. 只读取固定 SHA-256 的压缩包内的 state dict，使用 weights_only=True，依照[上游网络结构](https://github.com/dougsm/ggcnn/blob/master/models/ggcnn2.py)生成固定 300 × 300 的 ONNX 图。网络计算在 DirectML 上执行。20 张深度图的运行记录有 20 个 DirectML 节点事件。已通过 ONNX 结构检查和四个输出的形状、有限值检查，未与另一套 PyTorch GPU 后端逐数值比对。
3. 主视角是倾斜视图。整张深度图双线性缩放后按米减均值并截断到 ±1。取质量输出，按[上游后处理](https://github.com/dougsm/ggcnn/blob/master/models/common.py)以标准差 2 做平滑，再双线性还原。以 VLM 自选像素的可见表面为中心，在三维距离不超过 40 mm 的主图像素中取最高分。半径取夹爪约 80 mm 最大开度的一半。此搜索和投影为本实验配置。没有使用目标类别、实例、物体姿态或任务模板。
4. 不下发任何动作。角度和开度未接入控制器。预测文件全部生成后，才离线核对初态、双图、深度、相机矩阵和目标掩膜。主相机视角、尺度与 Cornell 训练域不同。这项检查不足以给深度模型做性能排名。

## 复现

使用已完成 A2 的目录。以下在独立 Windows 虚拟环境中执行，权重与 profile 只保留在本机。Linux 可改用兼容的 CUDA 版 ONNX Runtime 和 --provider CUDAExecutionProvider，尚未实测。

~~~powershell
python -m pip install onnx==1.17.0 onnxruntime-directml==1.23.0
New-Item -ItemType Directory -Force -Path .local/ggcnn
curl.exe -fL --retry 2 -o .local/ggcnn/upstream.zip https://github.com/dougsm/ggcnn/releases/download/v0.1/ggcnn2_weights_cornell.zip
python screen_depth.py predict runs/q38-order runs/q38-depth --archive .local/ggcnn/upstream.zip
python screen_depth.py score runs/q38-order runs/q38-depth
~~~

先查看 providers.json，再看 screen.csv。不要将评测标签用于在线候选筛选。
