import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("torch", reason="needs: uv sync --group train")

import torch
from tokenizers import Tokenizer, models, normalizers, pre_tokenizers
from torch import Tensor, nn
from transformers import BertConfig, BertModel, PreTrainedTokenizerFast

from arogya_ml.labeling.rows import INTENTS
from arogya_ml.nlp.lexicon import ModelSpan, load_lexicon
from arogya_ml.nlp.model import final
from arogya_ml.nlp.model.data import TAGS, to_example
from arogya_ml.nlp.model.export import OnnxModel, export_int8, parity
from arogya_ml.nlp.model.final_report import pipeline_scores, render_card, render_final, targets
from arogya_ml.nlp.model.joint import JointModel
from arogya_ml.nlp.model.train import predict

LEXICON = load_lexicon()
WORDS = ["[PAD]", "[UNK]", "i", "have", "fever", "no", "cough", "hello", "thanks"]


def tokenizer() -> PreTrainedTokenizerFast:
    core = Tokenizer(models.WordLevel({w: i for i, w in enumerate(WORDS)}, unk_token="[UNK]"))  # noqa: S106
    core.normalizer = normalizers.Lowercase()
    core.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    return PreTrainedTokenizerFast(tokenizer_object=core, pad_token="[PAD]", unk_token="[UNK]")  # noqa: S106


def tiny(seed: int = 0) -> JointModel:
    torch.manual_seed(seed)
    config = BertConfig(
        vocab_size=len(WORDS), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
        intermediate_size=16, max_position_embeddings=70,
    )  # fmt: skip
    return JointModel(BertModel(config), len(INTENTS)).eval()


def row(text: str, *symptoms: tuple[str, str, bool], intent: str = "report_symptom") -> Any:
    entities = [
        {"start": text.index(w), "end": text.index(w) + len(w), "label": "SYMPTOM",
         "code": code, "negated": negated}
        for w, code, negated in symptoms
    ]  # fmt: skip
    return {"id": text, "text": text, "lang": "en", "intent": intent, "entities": entities,
            "source": "llm", "frame_hash": text}  # fmt: skip


# -- parity ------------------------------------------------------------------------------------


def test_parity_of_the_exported_model(tmp_path: Path) -> None:
    model = tiny()
    export_int8(model, tmp_path)
    found = parity(model, OnnxModel(tmp_path / "fp32.onnx"), tokenizer(), ["i have fever"] * 3, 32)
    assert found["intent_agreement"] == found["tag_agreement"] == 1
    assert found["max_prob_delta"] < 1e-3
    assert found["passed"] is True


def test_parity_fails_for_another_model(tmp_path: Path) -> None:
    class Wrong(nn.Module):
        def forward(self, ids: Tensor, mask: Tensor) -> tuple[Tensor, Tensor]:
            intents, tags = model(ids, mask)
            return -intents, -tags

    model = tiny()
    found = parity(model, Wrong(), tokenizer(), ["i have fever", "hello"], 32)
    assert found["intent_agreement"] == 0
    assert found["passed"] is False


def test_the_onnx_model_predicts_like_the_torch_model(tmp_path: Path) -> None:
    model = tiny()
    export_int8(model, tmp_path)
    examples = [to_example(row(t)) for t in ("i have fever no cough", "hello")]
    onnx = predict(OnnxModel(tmp_path / "fp32.onnx"), tokenizer(), examples, 32, batch_size=1)
    assert [o.prediction for o in onnx] == [
        o.prediction for o in predict(model, tokenizer(), examples, 32)
    ]


# -- training several seeds --------------------------------------------------------------------


@pytest.fixture
def fake_train(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Seed 1 is the best one. Returns the seeds that were trained."""
    trained: list[int] = []

    def train(*args: Any) -> Any:
        seed = args[-1]
        trained.append(seed)
        f1 = {0: 0.5, 1: 0.9, 2: 0.7}[seed]
        scores = {"intent_macro_f1": f1, "entity_f1": 1 - f1, "epoch": 3}
        return tiny(seed), tokenizer(), scores

    monkeypatch.setattr("arogya_ml.nlp.model.train.train", train)
    return trained


ROWS = [row(f"hello {i}") for i in range(20)]
BASE = final.Candidate("tiny", "tiny", "r", "tiny", "r")


def test_the_best_seed_by_validation_intent_f1_is_kept(
    tmp_path: Path, fake_train: list[int]
) -> None:
    final.train_seeds(BASE, {"max_len": 32}, ROWS, 3, tmp_path)
    model, _, info = final.load_trained(tmp_path)
    assert info["seed"] == 1 and len(info["runs"]) == 3
    ids = torch.tensor([[2, 3, 4]])
    assert torch.equal(model(ids, torch.ones_like(ids))[0], tiny(1)(ids, torch.ones_like(ids))[0])


def test_training_continues_after_the_last_finished_seed(
    tmp_path: Path, fake_train: list[int]
) -> None:
    final.train_seeds(BASE, {"max_len": 32}, ROWS, 2, tmp_path)
    final.train_seeds(BASE, {"max_len": 32}, ROWS, 3, tmp_path)
    assert fake_train == [0, 1, 2]
    assert final.load_trained(tmp_path)[2]["seed"] == 1


def test_other_data_never_replaces_a_trained_version(tmp_path: Path, fake_train: list[int]) -> None:
    final.train_seeds(BASE, {"max_len": 32}, ROWS, 1, tmp_path)
    with pytest.raises(final.FinalError, match="new version"):
        final.train_seeds(BASE, {"max_len": 32}, ROWS[:-1], 1, tmp_path)


def test_export_writes_what_the_app_needs(tmp_path: Path, fake_train: list[int]) -> None:
    final.train_seeds(BASE, {"max_len": 32}, ROWS, 1, tmp_path)
    result = final.export_version(tmp_path, ["i have fever"], force=True)
    assert {"model.int8.onnx", "tokenizer.json", "config.json", "labels.json"} <= {
        p.name for p in tmp_path.iterdir()
    }
    labels = json.loads((tmp_path / "labels.json").read_text())
    assert labels == {"intents": list(INTENTS), "tags": list(TAGS), "max_len": 32}
    assert result["int8_mb"] > 0


# -- evaluation --------------------------------------------------------------------------------


def test_pipeline_scores_need_the_right_place_and_the_right_code() -> None:
    rows = [row("I have fever, no cough", ("fever", "SYM_FEVER", False),
                ("cough", "SYM_COUGH", True))]  # fmt: skip
    # In the normalized text: "i have fever no cough"
    exact = [[ModelSpan(7, 12, 0.9, None), ModelSpan(16, 21, 0.9, None)]]
    scores = pipeline_scores(rows, exact, LEXICON)
    assert scores["span_code_f1"] == scores["code_f1"] == scores["negation_acc"] == 1
    assert scores["by_lang"]["en"]["span_code_f1"] == 1
    too_long = [[ModelSpan(2, 12, 0.9, None), ModelSpan(16, 21, 0.9, None)]]
    scores = pipeline_scores(rows, too_long, LEXICON)
    assert scores["span_code_f1"] == 0.5
    assert scores["code_f1"] == 1


def evaluation(acc: float) -> dict[str, Any]:
    lang = {"intent_macro_f1": 0.9, "span_code_f1": 0.9, "code_f1": 0.9}
    return {
        "version": "9.9.9", "date": "2026-01-01", "test": "test_v1.jsonl, 1 rows",
        "sources": ["llm"], "base": "tiny", "seed": 1, "training_rows": 20, "int8_mb": 118.0,
        "runs": [{"seed": 1, "intent_macro_f1": 0.9, "entity_f1": 0.8, "epoch": 3}],
        "parity": {"intent_agreement": 1.0, "tag_agreement": 0.99, "max_prob_delta": 0.01},
        "intent_acc": acc, "intent_macro_f1": 0.9, "entity_f1": 0.8, "span_code_f1": 0.9,
        "code_f1": 0.9, "negation_acc": 0.95, "uncoded": 0.1,
        "by_lang": {"bn": lang, "en": lang | {"span_code_f1": 0.7}},
        "emergency": {"found": 3, "total": 4, "false_alarms": 2},
        "intents": ["emergency", "greeting"], "confusion": [[3, 1], [2, 5]],
        "errors": [{"text": "a|b", "expected": "emergency", "found": "greeting"}],
        "p50_ms": 10.0, "p95_ms": 12.0,
    }  # fmt: skip


def test_targets_pass_fail_and_not_measured() -> None:
    state = {t.name: t.passed for t in targets(evaluation(0.89))}
    assert state["Intent accuracy"] is False
    assert state["Negation accuracy"] is True
    assert state["Symptom F1, weakest language"] is False  # en 0.7
    assert state["Browser p95 on a mid-range Android"] is None
    assert {t.name: t.passed for t in targets(evaluation(0.90))}["Intent accuracy"] is True


def test_report_and_card_say_what_is_missed_and_where_the_test_set_is_from() -> None:
    for text in (render_final(evaluation(0.5)), render_card(evaluation(0.5))):
        assert "not hand-written" in text
        assert "0.500" in text
    assert "**missed**" in render_final(evaluation(0.5))
    card = render_card(evaluation(0.5))
    for heading in ("Intended use", "Out of scope", "Training data", "Known failures", "Ethical"):
        assert heading in card
    assert "3 of 4" in card


# -- publishing --------------------------------------------------------------------------------


class Hub:
    def __init__(self, exists: bool = False) -> None:
        self.exists, self.uploaded = exists, []  # type: ignore[var-annotated]

    def file_exists(self, repo: str, path: str) -> bool:
        return self.exists

    def create_commit(self, repo: str, operations: Any, commit_message: str) -> None:
        self.uploaded += [o.path_in_repo for o in operations]


def release(folder: Path, passed: bool = True) -> None:
    for name in ("model.int8.onnx", "tokenizer.json", "config.json", "labels.json", "model.pt"):
        (folder / name).write_text(name)
    (folder / "export.json").write_text(json.dumps({"parity": {"passed": passed}}))
    (folder / "card.md").write_text("card")


def test_publish_uploads_the_app_files_and_not_the_weights(tmp_path: Path) -> None:
    release(tmp_path)
    hub = Hub()
    files = final.publish_version(tmp_path, tmp_path / "card.md", "1.0.0", "me/models", hub)
    names = ["model.int8.onnx", "tokenizer.json", "config.json", "labels.json", "README.md"]
    assert hub.uploaded == [f"models/nlp/1.0.0/{n}" for n in names]
    assert files[0]["size"] == len("model.int8.onnx") and len(files[0]["sha256"]) == 64


def test_publish_refuses_a_known_version_and_a_failed_export(tmp_path: Path) -> None:
    release(tmp_path)
    with pytest.raises(final.FinalError, match="already published"):
        final.publish_version(tmp_path, tmp_path / "card.md", "1.0.0", "me/models", Hub(True))
    release(tmp_path, passed=False)
    with pytest.raises(final.FinalError, match="parity"):
        final.publish_version(tmp_path, tmp_path / "card.md", "1.0.0", "me/models", Hub())
