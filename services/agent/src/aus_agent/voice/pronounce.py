"""Acronyms and names respelled for the speech engine only.

All-caps abbreviations are a common text-to-speech slip: "AU" can come out as "aw", "EMI" as
"emmy". A name can go wrong too: see `SOUNDS_LIKE`. Pipecat applies this to the synthesis request
alone; the caller's transcript, the console and the LLM's history keep the text as written. A
Sarvam pronunciation dictionary (SARVAM_TTS_DICT_ID) replaces this when one is configured. The
acronyms are not yet checked by ear on Bulbul v4.
"""

import re

SPELLED = ("AU", "EMI", "ATM", "UPI", "KYC", "FD", "NEFT", "IMPS", "RTGS", "OTP", "CVV", "SMS")
# Card names the voice says wrongly. "Altura" was heard as "Altitude", "Altude" or "Altio" in every
# language but English; spelled this way it is right in eight languages of nine (26 Dec 2026).
SOUNDS_LIKE = {"altura": "अल्टुरा"}
_NAME = re.compile(rf"(?<![A-Za-z0-9])({'|'.join(SOUNDS_LIKE)})(?![A-Za-z0-9])", re.I)
_ACRONYM = re.compile(rf"(?<![A-Za-z0-9])({'|'.join(SPELLED)})(?![A-Za-z0-9])")


def spell_acronyms(text: str) -> str:
    return _ACRONYM.sub(lambda m: " ".join(m.group(1)), text)


def respell_names(text: str) -> str:
    return _NAME.sub(lambda m: SOUNDS_LIKE[m.group(1).lower()], text)


async def spell_acronyms_transform(text: str, text_type: str) -> str:
    return respell_names(spell_acronyms(text))
