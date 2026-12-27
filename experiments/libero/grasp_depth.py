"""Convert the published Cornell GG-CNN2 state dict to a fixed 300x300 ONNX graph.
Architecture and checkpoint: https://github.com/dougsm/ggcnn/releases/tag/v0.1
Only the hash-pinned state dict is decoded. Never load the serialized model object.
"""

import argparse
import hashlib
import io
import zipfile
from pathlib import Path

import numpy as np

ZIP_SHA = "f71e3575fe70bea6817239f9fad98264af5cfd95dd9bbe69ff4144696f34f972"
DATA_SHA = "865d538a51d427f7ee84defc99e093bdf51eeb0627c302068037e52188c11d1c"
HEADS = ("pos", "cos", "sin", "width")


def convert(archive):
    import torch
    from onnx import TensorProto, checker, helper, numpy_helper

    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ZIP_SHA:
        raise ValueError("Unexpected upstream zip")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        data = z.read("ggcnn2_weights_cornell/epoch_50_cornell_statedict.pt")
    if hashlib.sha256(data).hexdigest() != DATA_SHA:
        raise ValueError("Unexpected checkpoint")
    state = torch.load(io.BytesIO(data), map_location="cpu", weights_only=True)
    tensors = [numpy_helper.from_array(v.numpy(), k) for k, v in state.items()]
    tensors.append(numpy_helper.from_array(np.array([1, 1, 2, 2], np.float32), "scale"))
    nodes = []
    prev = "depth"
    for i in range(20):
        name = f"features.{i}"
        out = f"layer{i}"
        if i in (4, 9):
            node = helper.make_node(
                "MaxPool", [prev], [out], kernel_shape=[2, 2], strides=[2, 2]
            )
        elif i in (14, 17):
            node = helper.make_node(
                "Resize",
                [prev, "", "scale"],
                [out],
                mode="linear",
                coordinate_transformation_mode="align_corners",
            )
        elif name + ".weight" in state:
            dilation = {10: 2, 12: 4}.get(i, 1)
            pad = (state[name + ".weight"].shape[-1] // 2) * dilation
            node = helper.make_node(
                "Conv",
                [prev, name + ".weight", name + ".bias"],
                [out],
                dilations=[dilation] * 2,
                pads=[pad] * 4,
            )
        else:
            node = helper.make_node("Relu", [prev], [out])
        nodes.append(node)
        prev = out
    for head in HEADS:
        nodes.append(
            helper.make_node(
                "Conv", [prev, head + "_output.weight", head + "_output.bias"], [head]
            )
        )

    def spec(k):
        return helper.make_tensor_value_info(k, TensorProto.FLOAT, [1, 1, 300, 300])

    graph = helper.make_graph(
        nodes, "cornell-ggcnn2", [spec("depth")], [spec(k) for k in HEADS], tensors
    )
    model = helper.make_model(
        graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9
    )
    checker.check_model(model, full_check=True)
    return model.SerializeToString()


def prepare(depth):
    from PIL import Image

    if depth.ndim != 2 or not np.isfinite(depth).all() or np.any(depth <= 0):
        raise ValueError("Expected positive metric depth")
    data = np.asarray(
        Image.fromarray(depth.astype(np.float32)).resize(
            (300, 300), Image.Resampling.BILINEAR
        )
    )
    return np.clip(data - data.mean(), -1, 1)[None, None]


def predict(session, depth):
    from scipy.ndimage import gaussian_filter

    heads = session.run(list(HEADS), {"depth": prepare(depth)})
    if not all(h.shape == (1, 1, 300, 300) and np.isfinite(h).all() for h in heads):
        raise ValueError("Invalid outputs")
    q, c, s, w = [h[0, 0] for h in heads]
    return (
        gaussian_filter(q, 2, mode="nearest"),
        gaussian_filter(np.arctan2(s, c) / 2, 2, mode="nearest"),
        gaussian_filter(w * 150, 1, mode="nearest"),
    )


def create(archive, provider, folder):
    import onnxruntime as ort

    if (
        provider not in ("DmlExecutionProvider", "CUDAExecutionProvider")
        or provider not in ort.get_available_providers()
    ):
        raise RuntimeError("GPU backend unavailable")
    opt = ort.SessionOptions()
    opt.enable_mem_pattern = False
    opt.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opt.enable_profiling = True
    opt.profile_file_prefix = str(folder / "profile")
    session = ort.InferenceSession(
        convert(archive), sess_options=opt, providers=[provider]
    )
    session.disable_fallback()
    if session.get_providers()[0] != provider:
        raise RuntimeError("GPU initialization failed")
    return session


def finish(session, provider):
    import json
    from collections import Counter

    events = json.loads(Path(session.end_profiling()).read_bytes())
    counts = Counter(
        e["args"]["provider"] for e in events if e.get("args", {}).get("provider")
    )
    if not counts.get(provider):
        raise RuntimeError("No evidence of GPU execution")
    return dict(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("file", type=Path)
    p.add_argument("--provider", default="DmlExecutionProvider")
    a = p.parse_args()
    session = create(a.archive, a.provider, a.archive.parent)
    with np.load(a.file) as src:
        for head in predict(session, src["depth"]):
            print(head.shape, float(head.min()), float(head.max()))
    print(finish(session, a.provider))
