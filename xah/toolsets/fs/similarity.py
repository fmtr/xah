from difflib import SequenceMatcher
from typing import ClassVar


class SimilarityValidator:
    SIMILARITY_MIN_LENGTH: ClassVar[int] = 250
    SIMILARITY_MIN_PERCENT: ClassVar[int] = 80
    MESSAGE: ClassVar[str]

    @classmethod
    def score(cls, before: str, after: str) -> int:
        return round(SequenceMatcher(None, before, after).ratio() * 100)

    def similarity_warnings(self, before: str, after: str) -> list[str]:
        if min(len(before), len(after)) < self.SIMILARITY_MIN_LENGTH:
            return []

        similarity = self.score(before, after)
        if similarity < self.SIMILARITY_MIN_PERCENT:
            return []

        return [self.MESSAGE.format(similarity=similarity)]
