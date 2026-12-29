"""The words of a preview language for a sentence written in English (decisions 85 and 135).

Most need no translation: the bank writes its own sentences in the caller's language, and the
agent's fixed lines are in `native_lines`. What is left, such as an English sentence the LLM
wrote on a Tamil call, goes through Sarvam's translate API. It stays in English when:
- it has keypad instructions. Measured 15 Dec: one Punjabi translation said "press 1" for no,
  which would turn a "no" into a confirmation;
- the translation fails or takes longer than the timeout; or
- the translation lost or changed a figure: every digit run and every reference
  (AU-20261215-0042) must come through unchanged.

Translations are cached per call. The text is never logged. Measured 15 Dec: about 1.2 s per
sentence (sarvam-translate:v1).
"""

import asyncio
import re
from collections import Counter
from typing import TYPE_CHECKING

import httpx
from loguru import logger

from aus_agent.language import PREVIEW, ReplyLanguage, is_preview
from aus_agent.native_lines import native_line
from aus_agent.safety.numbers import ascii_digits
from aus_agent.speech_keys import SpeechKeys, post_with, speech_keys

if TYPE_CHECKING:
    from aus_agent.config import AgentSettings

SARVAM_TRANSLATE_URL = "https://api.sarvam.ai/translate"
DEFAULT_MODEL = "sarvam-translate:v1"
_RUN = re.compile(r"\d+(?:[.,]\d+)*")
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_REFERENCE = re.compile(r"\bAU-[A-Z0-9-]+", re.I)
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")
_KEYPAD = re.compile(r"\b(?:press|enter|keypad|dial|type)\b|#|दबा", re.I)
# "card ending 4 7 6 1" came back as "card whose end date is ..." in Marathi, Bengali and
# Gujarati (15 Dec): the digits survive, so the figure check passes, but the meaning is lost.
# Said plainly before translating, it reads as the last digits.
_ENDING = re.compile(r"\bending(?:\s+in)?(?=\s+\d)", re.I)


def written_in(text: str, lang: ReplyLanguage) -> bool:
    """Is it in the language already? For Marathi, any Devanagari: on a Marathi call the bank
    writes Marathi or English, never Hindi."""
    return bool(re.search(f"[{PREVIEW[lang].chars or 'ऀ-ॣ'}]", text))


def for_translation(text: str) -> str:
    """The English sentence reworded where a literal translation goes wrong."""
    return _ENDING.sub("with last digits", text)


def keeps_figures(source: str, translated: str) -> bool:
    """True when the translation has the same figures and references as the source.

    Digit runs are compared as a multiset (word order changes between languages); a card ending
    said digit by digit ("4 7 6 1") may come back joined, so the digits in order also count."""
    src, out = ascii_digits(source), ascii_digits(translated)
    if Counter(m.upper() for m in _REFERENCE.findall(src)) != Counter(
        m.upper() for m in _REFERENCE.findall(out)
    ):
        return False
    if Counter(_RUN.findall(src)) == Counter(_RUN.findall(out)):
        return True
    return re.sub(r"\D", "", src) == re.sub(r"\D", "", out)


async def _same(text: str) -> str:
    return text


class Translator:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        timeout: float = 2.5,
        client: httpx.AsyncClient | None = None,
        keys: SpeechKeys | None = None,
    ) -> None:
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self._keys = keys or SpeechKeys(api_key)
        self._client = client
        self._owns_client = client is None
        self._cache: dict[tuple[ReplyLanguage, str], str] = {}
        self.fallbacks = 0  # sentences spoken in English because translation failed

    async def to(self, text: str, lang: ReplyLanguage) -> str:
        """The text in the given preview language: ours where we have written it, else
        translated. A keypad sentence, or one that cannot be translated safely, stays as it was."""
        if not is_preview(lang) or not text.strip() or written_in(text, lang):
            return text
        if (ours := native_line(text.strip(), lang)) is not None:
            return ours
        if not self.api_key:
            return text
        runs: list[tuple[bool, list[str]]] = []  # (keep in English, sentences)
        for sentence in _SENTENCE.split(text.strip()):
            keep = bool(_KEYPAD.search(sentence))
            if runs and runs[-1][0] == keep:
                runs[-1][1].append(sentence)
            else:
                runs.append((keep, [sentence]))
        parts = await asyncio.gather(
            *(_same(" ".join(r)) if keep else self._one(" ".join(r), lang) for keep, r in runs)
        )
        return " ".join(parts)

    async def _one(self, text: str, lang: ReplyLanguage) -> str:
        if (hit := self._cache.get((lang, text))) is not None:
            return hit
        source = for_translation(text)
        try:
            out = await asyncio.wait_for(self._request(source, lang), self.timeout)
        except Exception as exc:  # timeout, network, HTTP error: speak the original
            self.fallbacks += 1
            logger.warning(f"translation to {lang.value} failed ({type(exc).__name__}); English")
            return text
        out = ascii_digits(out or "").strip()
        if not out or not keeps_figures(source, out):
            self.fallbacks += 1
            logger.warning(f"translation to {lang.value} changed a figure; English used")
            return text
        self._cache[(lang, text)] = out
        return out

    async def _request(self, text: str, lang: ReplyLanguage) -> str:
        body = {
            "input": text,
            "source_language_code": "hi-IN" if _DEVANAGARI.search(text) else "en-IN",
            "target_language_code": lang.value,
            "model": self.model,
        }
        if self._client is None:  # one connection per call: no TLS handshake per sentence
            self._client = httpx.AsyncClient(timeout=self.timeout)
        client = self._client
        resp = await post_with(
            self._keys,
            lambda key: client.post(
                SARVAM_TRANSLATE_URL, json=body, headers={"API-Subscription-Key": key}
            ),
        )
        resp.raise_for_status()
        return resp.json().get("translated_text", "")

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None


def translator_for(settings: "AgentSettings") -> Translator:
    return Translator(
        settings.sarvam_api_key.get_secret_value(),
        model=settings.sarvam_translate_model,
        keys=speech_keys(settings),
    )
