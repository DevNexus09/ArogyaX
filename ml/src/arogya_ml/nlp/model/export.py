"""Quick int8 ONNX export, to compare size and speed. Task 5.8 does the real export."""

import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic

from arogya_ml.nlp.model.joint import JointModel

MB = 1_000_000


def export_int8(model: JointModel, folder: Path) -> tuple[float, float]:
    """Writes fp32.onnx and int8.onnx and returns their sizes in MB."""
    folder.mkdir(parents=True, exist_ok=True)
    fp32, int8 = folder / "fp32.onnx", folder / "int8.onnx"
    ids = torch.ones(2, 16, dtype=torch.long)
    axes = {0: "batch", 1: "tokens"}
    # dynamo=False: the new exporter needs onnxscript, which is not a dependency.
    torch.onnx.export(
        model.cpu().eval(), (ids, torch.ones_like(ids)), str(fp32), dynamo=False, opset_version=17,
        input_names=["input_ids", "attention_mask"], output_names=["intent", "tags"],
        dynamic_axes={"input_ids": axes, "attention_mask": axes, "intent": {0: "batch"},
                      "tags": axes},
    )  # fmt: skip
    quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QInt8)
    return fp32.stat().st_size / MB, int8.stat().st_size / MB


def latency_ms(path: Path, tokens: int = 64, runs: int = 200) -> tuple[float, float]:
    """p50 and p95 for one message on one CPU thread."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
    ids = np.ones((1, tokens), dtype=np.int64)
    inputs = {"input_ids": ids, "attention_mask": ids}
    times = []
    for _ in range(runs + 10):
        start = time.perf_counter()
        session.run(None, inputs)
        times.append((time.perf_counter() - start) * 1000)
    p50, p95 = np.percentile(times[10:], [50, 95])  # the first ones are warm-up
    return float(p50), float(p95)
