"""Keeps repeated and almost repeated sentences out of the dataset."""

from collections import defaultdict

import regex

from arogya_ml.synth.frames import nfc


def norm_key(text: str) -> str:
    text = regex.sub(r"[^\w\s]", " ", nfc(text).lower())
    return " ".join(text.split())


def grams(key: str, n: int = 5) -> frozenset[str]:
    return frozenset(key[i : i + n] for i in range(max(1, len(key) - n + 1)))


class Deduper:
    def __init__(self, threshold: float = 0.9) -> None:
        self.threshold = threshold
        self._keys: set[str] = set()
        self._grams: list[frozenset[str]] = []
        self._postings: defaultdict[str, list[int]] = defaultdict(list)

    def add(self, text: str) -> bool:
        """Remember the text. False if it, or a near copy, is already there."""
        key = norm_key(text)
        if not key or key in self._keys:
            return False
        mine = grams(key)
        # A near copy shares > threshold of my grams, so it must share one of these rarest few.
        few = sorted(mine, key=lambda g: (len(self._postings.get(g, ())), g))
        few = few[: int(len(mine) * (1 - self.threshold)) + 1]
        for other in {i for g in few for i in self._postings.get(g, ())}:
            theirs = self._grams[other]
            if len(mine & theirs) / len(mine | theirs) > self.threshold:
                return False
        self._keys.add(key)
        for g in mine:
            self._postings[g].append(len(self._grams))
        self._grams.append(mine)
        return True
