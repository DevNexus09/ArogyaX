"""Trains one candidate with one seed and predicts with it."""

import copy
from collections.abc import Sequence
from typing import Any, NamedTuple

import torch
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup, set_seed

from arogya_ml.labeling.rows import INTENTS
from arogya_ml.nlp.model.data import TAGS, Example, align_labels, first_tokens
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
    model: JointModel, tokenizer: Any, examples: Sequence[Example], max_len: int
) -> list[Output]:
    model.eval()
    where = next(model.parameters()).device
    outputs = []
    for at in range(0, len(examples), 64):
        batch = examples[at : at + 64]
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
