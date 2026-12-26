"""Trains one candidate with one seed and predicts with it."""

import copy
from collections.abc import Sequence
from typing import Any, NamedTuple

import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup, set_seed

from arogya_ml.labeling.rows import INTENTS
from arogya_ml.nlp.lexicon import ModelSpan
from arogya_ml.nlp.model.data import TAGS, Example, align_labels, decode_spans, first_tokens
from arogya_ml.nlp.model.joint import JointModel, joint_loss
from arogya_ml.nlp.model.metrics import Prediction, evaluate


class Output(NamedTuple):
    prediction: Prediction
    intent_prob: float
    tag_probs: list[float]


def device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_encoder(model: str, revision: str = "main") -> Any:
    # float32: some checkpoints are stored in half precision, which GradScaler cannot train.
    # No kernels: on CUDA they swap in GPU-only operators, which breaks the export on the CPU.
    return AutoModel.from_pretrained(
        model, revision=revision, dtype=torch.float32, use_kernels=False
    )


def _encode(tokenizer: Any, examples: Sequence[Example], max_len: int) -> Any:
    return tokenizer(
        [e.text for e in examples], truncation=True, max_length=max_len, padding=True,
        return_offsets_mapping=True, return_tensors="pt",
    )  # fmt: skip


@torch.no_grad()
def predict(
    model: nn.Module, tokenizer: Any, examples: Sequence[Example], max_len: int,
    batch_size: int = 64,
) -> list[Output]:  # fmt: skip
    model.eval()
    where = next(model.parameters(), torch.empty(0)).device  # an OnnxModel has no parameters
    outputs = []
    for at in range(0, len(examples), batch_size):
        batch = examples[at : at + batch_size]
        encoded = _encode(tokenizer, batch, max_len)
        intents, tags = model(encoded["input_ids"].to(where), encoded["attention_mask"].to(where))
        intent_probs, intent_ids = intents.float().softmax(-1).cpu().max(-1)
        tag_probs, tag_ids = tags.float().softmax(-1).cpu().max(-1)
        for n, example in enumerate(batch):
            firsts = first_tokens(example.text, encoded["offset_mapping"][n].tolist())
            cut_off = len(example.tags) - len(firsts)
            found = [TAGS[int(tag_ids[n, i])] for i in firsts] + ["O"] * cut_off
            probs = [float(tag_probs[n, i]) for i in firsts] + [0.0] * cut_off
            prediction = Prediction(INTENTS[int(intent_ids[n])], found)
            outputs.append(Output(prediction, float(intent_probs[n]), probs))
    return outputs


def score(outputs: Sequence[Output], examples: Sequence[Example]) -> dict[str, Any]:
    gold = [Prediction(e.intent, e.tags) for e in examples]
    return evaluate(gold, [o.prediction for o in outputs], [e.lang for e in examples])


def symptom_spans(output: Output, example: Example) -> list[ModelSpan]:
    return [
        ModelSpan(start, end, prob, None)
        for start, end, label, prob in decode_spans(
            example.text, output.prediction.tags, output.tag_probs
        )
        if label == "SYMPTOM"
    ]


def top_errors(outputs: Sequence[Output], examples: Sequence[Example]) -> list[dict[str, str]]:
    """20 mistakes: wrong intents first, the most certain ones on top; then wrong tags."""
    wrong = [
        (o.prediction.intent == e.intent, -o.intent_prob, e, o)
        for o, e in zip(outputs, examples, strict=True)
        if (o.prediction.intent, o.prediction.tags) != (e.intent, e.tags)
    ]
    wrong.sort(key=lambda w: w[:2])

    def show(text: str, intent: str, tags: list[str]) -> str:
        spans = decode_spans(text, tags, [1.0] * len(tags))
        return "; ".join([intent, *(f"{x[2]}={text[x[0] : x[1]]}" for x in spans)])

    return [
        {"text": e.text, "expected": show(e.text, e.intent, e.tags),
         "found": show(e.text, o.prediction.intent, o.prediction.tags)}
        for _, _, e, o in wrong[:20]
    ]  # fmt: skip


def train(
    model_id: tuple[str, str], tokenizer_id: tuple[str, str],
    training: Sequence[Example], val: Sequence[Example], settings: dict[str, Any], seed: int,
) -> tuple[JointModel, Any, dict[str, Any]]:  # fmt: skip
    """The model of the best epoch, its tokenizer and its validation scores."""
    set_seed(seed)
    where = device()
    fp16 = settings["fp16"] and where.type == "cuda"
    max_len, batch_size = settings["max_len"], settings["batch"]
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_id[0], revision=tokenizer_id[1])
    model = JointModel(load_encoder(*model_id), len(INTENTS)).to(where)
    optimizer = torch.optim.AdamW(model.parameters(), lr=settings["lr"], weight_decay=0.01)
    steps = -(-len(training) // batch_size) * settings["epochs"]
    schedule = get_linear_schedule_with_warmup(optimizer, int(steps * settings["warmup"]), steps)
    scaler = torch.amp.GradScaler(enabled=fp16)
    best: dict[str, Any] = {}
    best_state: dict[str, Any] = {}
    waited = 0
    for epoch in range(settings["epochs"]):
        model.train()
        order = torch.randperm(len(training)).tolist()
        for at in range(0, len(order), batch_size):
            batch = [training[i] for i in order[at : at + batch_size]]
            encoded = _encode(tokenizer, batch, max_len)
            length = encoded["input_ids"].shape[1]
            tags = torch.tensor([
                align_labels(e.text, e.tags, encoded["offset_mapping"][n].tolist())
                for n, e in enumerate(batch)
            ]).view(-1, length)  # fmt: skip
            intents = torch.tensor([INTENTS.index(e.intent) for e in batch])
            with torch.autocast(where.type, dtype=torch.float16, enabled=fp16):
                intent_logits, tag_logits = model(
                    encoded["input_ids"].to(where), encoded["attention_mask"].to(where)
                )
            loss = joint_loss(
                intent_logits.float(), tag_logits.float(), intents.to(where), tags.to(where),
                settings["tag_weight"],
            )  # fmt: skip
            optimizer.zero_grad()
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            schedule.step()
        scores = score(predict(model, tokenizer, val, max_len), val)
        mean = (scores["intent_macro_f1"] + scores["entity_f1"]) / 2
        print(f"  epoch {epoch + 1}: val mean F1 {mean:.4f}", flush=True)
        if not best or mean > best["mean"]:
            best, waited = {**scores, "mean": mean, "epoch": epoch + 1}, 0
            best_state = copy.deepcopy({k: v.cpu() for k, v in model.state_dict().items()})
        else:
            waited += 1
            if waited >= settings["patience"]:
                break
    model.load_state_dict(best_state)
    return model, tokenizer, best
