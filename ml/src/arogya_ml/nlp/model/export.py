"""int8 ONNX export, and the check that it answers like the trained model."""

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from torch import Tensor, nn

from arogya_ml.nlp.model.joint import JointModel

MB = 1_000_000
MIN_INTENT_AGREEMENT, MIN_TAG_AGREEMENT = 0.99, 0.98


class OnnxModel(nn.Module):
    """An exported model that can stand in for the JointModel."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])

    def forward(self, input_ids: Tensor, attention_mask: Tensor) -> tuple[Tensor, Tensor]:
        inputs = {"input_ids": input_ids.numpy(), "attention_mask": attention_mask.numpy()}
        intents, tags = self.session.run(None, inputs)
        return torch.from_numpy(intents), torch.from_numpy(tags)


@torch.no_grad()
def parity(
    model: nn.Module, exported: nn.Module, tokenizer: Any, texts: Sequence[str], max_len: int
) -> dict[str, Any]:
    """Text by text, as in the app: a batch would change the int8 ranges."""
    same_intent, same_tag, delta = 0, [], 0.0
    for text in texts:
        encoded = tokenizer(text, truncation=True, max_length=max_len, return_tensors="pt",
                            return_offsets_mapping=True)  # fmt: skip
        inputs = encoded["input_ids"], encoded["attention_mask"]
        # Special tokens have an empty range; the app ignores their tags.
        real = [i for i, (start, end) in enumerate(encoded["offset_mapping"][0]) if start < end]
        (intents, tags), (other_intents, other_tags) = model(*inputs), exported(*inputs)
        a, b = tags[0, real], other_tags[0, real]
        same_intent += int(intents.argmax() == other_intents.argmax())
        same_tag += (a.argmax(-1) == b.argmax(-1)).tolist()
        for x, y in ((intents, other_intents), (a, b)):
            if x.numel():
                delta = max(delta, float((x.softmax(-1) - y.softmax(-1)).abs().max()))
    intent, tag = same_intent / len(texts), sum(same_tag) / max(1, len(same_tag))
    return {
        "texts": len(texts), "tokens": len(same_tag), "intent_agreement": intent,
        "tag_agreement": tag, "max_prob_delta": delta,
        "passed": intent >= MIN_INTENT_AGREEMENT and tag >= MIN_TAG_AGREEMENT,
    }  # fmt: skip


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
    # reduce_range: without it, CPUs without VNNI overflow and answer differently from others.
    quantize_dynamic(
        str(fp32), str(int8), weight_type=QuantType.QInt8, per_channel=True, reduce_range=True
    )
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
