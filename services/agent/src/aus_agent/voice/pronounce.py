"""Acronyms spelled out for the speech engine only.

All-caps abbreviations are a common text-to-speech slip: "AU" can come out as "aw", "EMI" as
"emmy". Pipecat applies this to the synthesis request alone; the caller's transcript, the
console and the LLM's history keep the text as written. A Sarvam pronunciation dictionary
(SARVAM_TTS_DICT_ID) replaces this when one is configured. Not yet checked by ear on Bulbul v4.
"""

import re

SPELLED = ("AU", "EMI", "ATM", "UPI", "KYC", "FD", "NEFT", "IMPS", "RTGS", "OTP", "CVV", "SMS")
_ACRONYM = re.compile(rf"(?<![A-Za-z0-9])({'|'.join(SPELLED)})(?![A-Za-z0-9])")


def spell_acronyms(text: str) -> str:
    return _ACRONYM.sub(lambda m: " ".join(m.group(1)), text)


async def spell_acronyms_transform(text: str, text_type: str) -> str:
    return spell_acronyms(text)
