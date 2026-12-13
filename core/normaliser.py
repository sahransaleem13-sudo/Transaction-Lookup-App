"""
Text normalisation and cleaning engine for Australian bank and accounting descriptions.
Strips dates, reference codes, long numbers, card masks, and customizable noise words.
"""

import json
import os
import re
from typing import List, Optional, Set

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config",
    "noise_words.json",
)

DEFAULT_NOISE_WORDS = [
    "payment", "payments", "transfer", "transfers", "trans", "ref", "reference",
    "eftpos", "direct debit", "direct credit", "fast transfer", "commbiz",
    "commbank", "anz", "nab", "westpac", "macquarie", "card", "card xx",
    "value date", "aud", "visa", "mastercard", "mc", "inv", "invoice", "paying",
    "fee", "fees", "purchase", "purchases", "deposit", "withdrawal",
    "closing entry", "pay period ending", "pty", "ltd", "inc"
]


def load_noise_config(config_path: str = DEFAULT_CONFIG_PATH) -> dict:
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"noise_words": DEFAULT_NOISE_WORDS, "strip_regexes": []}


def save_noise_config(config: dict, config_path: str = DEFAULT_CONFIG_PATH) -> None:
    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)


class TextNormaliser:
    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.reload_config()

    def reload_config(self) -> None:
        config = load_noise_config(self.config_path)
        self.noise_words: List[str] = sorted(
            config.get("noise_words", DEFAULT_NOISE_WORDS),
            key=lambda w: len(w),
            reverse=True,  # Match longer phrases first (e.g. 'direct debit' before 'debit')
        )
        self.strip_regexes: List[re.Pattern] = [
            re.compile(p, re.IGNORECASE) for p in config.get("strip_regexes", [])
        ]
        # Core regexes for financial string cleansing
        self._date_re = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", re.IGNORECASE)
        self._value_date_re = re.compile(r"value\s+date:?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}", re.IGNORECASE)
        self._card_re = re.compile(r"\bcard\s+(?:xx)?[a-z0-9]*\b", re.IGNORECASE)
        self._long_num_re = re.compile(r"\b\d{5,}\b")
        self._ref_code_re = re.compile(r"\b(?=[a-z0-9]*[a-z])(?=[a-z0-9]*\d)[a-z0-9]{7,}\b", re.IGNORECASE)
        self._fb_code_re = re.compile(r"\*[a-z0-9]{8,}", re.IGNORECASE)

    def clean(self, text: Optional[str]) -> str:
        if not text or not isinstance(text, str):
            return ""

        s = text.lower()

        # 1. Remove date and value date annotations
        s = self._value_date_re.sub(" ", s)
        s = self._date_re.sub(" ", s)

        # 2. Remove card patterns (e.g. Card xx0000)
        s = self._card_re.sub(" ", s)

        # 3. Remove Facebook / Ad tracking codes like *ABC123XY5N2
        s = self._fb_code_re.sub(" ", s)

        # 4. Remove custom configured regexes
        for pattern in self.strip_regexes:
            s = pattern.sub(" ", s)

        # 5. Remove reference/alphanumeric transaction codes (e.g. A00AA1B00CDE, 202607SC003)
        s = self._ref_code_re.sub(" ", s)

        # 6. Remove long number sequences (BSBs/accounts/batch numbers)
        s = self._long_num_re.sub(" ", s)

        # 7. Strip noise phrases and words
        for noise in self.noise_words:
            # Word boundary check for noise word
            escaped = re.escape(noise.lower().strip())
            s = re.sub(r"(?<!\w)" + escaped + r"(?!\w)", " ", s)

        # 8. Remove non-alphanumeric punctuation except space
        s = re.sub(r"[^a-z0-9\s]", " ", s)

        # 9. Normalise whitespace
        tokens = [t for t in s.split() if len(t) > 1 and not t.isdigit()]
        return " ".join(tokens)

    def get_tokens(self, text: Optional[str]) -> Set[str]:
        cleaned = self.clean(text)
        return set(cleaned.split())
