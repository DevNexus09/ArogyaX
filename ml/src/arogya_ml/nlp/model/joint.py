"""One pretrained encoder with two heads: the intent of the message and a tag per token."""

from typing import Any

import torch
from torch import Tensor, nn

from arogya_ml.nlp.model.data import IGNORE, TAGS


class JointModel(nn.Module):
    def __init__(self, encoder: Any, n_intents: int, dropout: float = 0.1) -> None:
        super().__init__()
        self.encoder = encoder
        self.dropout = nn.Dropout(dropout)
        self.intent_head = nn.Linear(encoder.config.hidden_size, n_intents)
        self.tag_head = nn.Linear(encoder.config.hidden_size, len(TAGS))

    def forward(self, input_ids: Tensor, attention_mask: Tensor) -> tuple[Tensor, Tensor]:
        hidden = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        mean = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)
        return self.intent_head(self.dropout(mean)), self.tag_head(self.dropout(hidden))


def joint_loss(
    intent_logits: Tensor, tag_logits: Tensor, intents: Tensor, tags: Tensor, weight: float = 1.0
) -> Tensor:
    intent = nn.functional.cross_entropy(intent_logits, intents)
    # Mean over the labelled tokens; clamp because a batch may have none (0/0 is NaN).
    total = nn.functional.cross_entropy(
        tag_logits.flatten(0, 1), tags.flatten(), ignore_index=IGNORE, reduction="sum"
    )
    return intent + weight * total / torch.clamp((tags != IGNORE).sum(), min=1)
