from pathlib import Path

import pytest

pytest.importorskip("torch", reason="needs: uv sync --group train")

import torch
from transformers import BertConfig, BertModel

from arogya_ml.nlp.model.data import IGNORE, TAGS
from arogya_ml.nlp.model.export import export_int8, latency_ms
from arogya_ml.nlp.model.joint import JointModel, joint_loss
from arogya_ml.nlp.model.train import load_encoder


def tiny() -> JointModel:
    torch.manual_seed(0)
    config = BertConfig(
        vocab_size=50, hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
        intermediate_size=16, max_position_embeddings=70,
    )  # fmt: skip
    return JointModel(BertModel(config, add_pooling_layer=False), n_intents=14).eval()


def test_output_and_loss_shapes() -> None:
    ids = torch.randint(0, 50, (3, 8))
    intents, tags = tiny()(ids, torch.ones_like(ids))
    assert intents.shape == (3, 14)
    assert tags.shape == (3, 8, len(TAGS))
    loss = joint_loss(intents, tags, torch.tensor([0, 1, 2]), torch.zeros_like(ids))
    assert loss.shape == () and loss > 0


def test_padding_changes_nothing() -> None:
    model, ids = tiny(), torch.randint(1, 50, (1, 5))
    padded = torch.cat([ids, torch.zeros(1, 3, dtype=torch.long)], dim=1)
    mask = (torch.arange(8) < 5).long()[None]
    short, long = model(ids, torch.ones_like(ids)), model(padded, mask)
    assert torch.allclose(short[0], long[0], atol=1e-5)
    assert torch.allclose(short[1], long[1][:, :5], atol=1e-5)


def test_loss_weights_the_tokens_and_skips_ignored_ones() -> None:
    intents, tags = torch.randn(2, 14), torch.randn(2, 4, len(TAGS))
    gold, labels = torch.tensor([3, 4]), torch.zeros(2, 4, dtype=torch.long)
    zero, one, two = (joint_loss(intents, tags, gold, labels, weight=w) for w in (0.0, 1.0, 2.0))
    assert torch.isclose(two - one, one - zero)
    # A batch without any labelled token must not turn the loss into NaN.
    empty = joint_loss(intents, tags, gold, torch.full((2, 4), IGNORE))
    assert torch.isclose(empty, zero)


def test_int8_export_runs_with_other_lengths(tmp_path: Path) -> None:
    fp32, int8 = export_int8(tiny(), tmp_path)
    assert fp32 > 0 and int8 > 0
    p50, p95 = latency_ms(tmp_path / "int8.onnx", tokens=33, runs=5)
    assert 0 < p50 <= p95


def test_encoder_does_not_use_gpu_only_kernels(tmp_path: Path) -> None:
    # On CUDA they replace GELU by an operator that the ONNX export on the CPU cannot run.
    tiny().encoder.save_pretrained(tmp_path)
    assert load_encoder(str(tmp_path)).use_kernels is False
