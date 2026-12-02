import hashlib
import math
import re
from collections import Counter

_TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+")
_STOPWORDS = {
    "一个",
    "这个",
    "可以",
    "应该",
    "以及",
    "因为",
    "所以",
    "我们",
    "用户",
    "系统",
    "the",
    "and",
    "with",
}


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for part in _TOKEN_PATTERN.findall(text.casefold()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", part):
            tokens.extend(
                part[index : index + 2]
                for index in range(max(len(part) - 1, 1))
                if part[index : index + 2] not in _STOPWORDS
            )
        elif len(part) > 1 and part not in _STOPWORDS:
            tokens.append(part)
    return tokens


def embed_text(text: str, dimensions: int = 64) -> list[float]:
    vector = [0.0] * dimensions
    counts = Counter(tokenize(text))
    for token, count in counts.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    return max(-1.0, min(1.0, sum(a * b for a, b in zip(left, right, strict=True))))
