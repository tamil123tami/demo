"""Base interfaces for translation providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class TranslationResult:
    """Structured result returned by a translation provider."""

    source_text: str
    translated_text: str
    source_lang: str
    target_lang: str
    model_name: str
    latency_ms: float
    device: str
    metadata: dict[str, Any] = field(default_factory=dict)


class TranslationProvider(ABC):
    """Abstract base class for pluggable English-to-Tamil translation engines."""

    @abstractmethod
    def load(self) -> None:
        """Load underlying model/tokenizer resources into memory."""

    @abstractmethod
    def translate(
        self,
        text: str,
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> TranslationResult:
        """Translate a single text string."""

    @abstractmethod
    def translate_batch(
        self,
        texts: list[str],
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> list[TranslationResult]:
        """Translate a batch of text strings."""
