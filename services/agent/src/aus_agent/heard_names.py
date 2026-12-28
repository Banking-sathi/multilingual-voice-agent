"""Product names that speech recognition writes as another word, put right before the LLM.

Each entry was seen in a live call or in the recorded questions of 26 and 27 Dec 2026, or is a
likely spelling that led to the wrong product in the typed test of 27 Dec 2026. Only spellings that
cannot mean anything else in a bank call belong here: "बेटा, credit card" may be an elder talking to
us, so it is left as it is.
"""

import re

_CARD = r"(?=\s+(?:credit\s+)?card\b|\s+(?:क्रेडिट\s+)?कार्ड)"
_MISHEARD: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), name)
    for pattern, name in (
        # The bank is a mutual fund and "SIF distributor". In AU-20261229-011293 SIF was never
        # written once: Xcite, Exide, SIP, Xylo and XIF were. There is no SIP or Xcite distributor.
        (r"\bX\s?I\s?F\b|\bS\.\s?I\.\s?F\b\.?|\bS I F\b|एस\s?आई\s?एफ़?(?![\u0900-\u0963])", "SIF"),
        (
            r"\b(?:SIP|CIF|SIFF|SEF|(?:A-?\s?)?(?:Xcite|Exide|Excite)|Xylo)"
            r"(?=\s+(?:का |की |के )?distribut)",
            "SIF",
        ),
        (r"\b(SIP\s+(?:नहीं|नही|nahin?)\W+)SIP\b", r"\1SIF"),
        (r"\b(not\s+(?:an?\s+)?SIP\W+)SIP\b", r"\1SIF"),
        (r"\bco(?:vi|vid|wi|we)[\s-]*sh(?:ie|ei|ee|i)ld\b", "COVID Shield"),
        (r"(?:कोविड|कोवि|कोवी)[\s-]*(?:शील्ड|शिल्ड)", "COVID Shield"),
        (r"\b(?:planet|janet|plant|planned)\s+(?:first|fast|1st)\b", "Planet First"),
        (r"(?:प्लैनेट|प्लेनेट|प्लानेट|जैनेट)\s+(?:फर्स्ट|फ़र्स्ट|फास्ट)", "Planet First"),
        (r"\b(NR[EO])FD\b", r"\1 FD"),
        (r"\bAUCA\b", "AU CA"),
        # "No more card." was taken for "I have no more questions" (AU-20261227-008948).
        # "Want to know more card benefits" and "have no more card questions" stay as they are.
        (
            r"(?<!to )(?<!have )(?<!want )(?<!need )\b"
            rf"(?:(?:no|know)[\s-]*mo(?:re)?|nommo|nomi|nemo|namo|momo){_CARD}",
            "NOMO",
        ),
        (r"(?:नो\s*मोर|नोमो|नमो|नेमो|मोमो)" + _CARD, "NOMO"),
        (rf"\b(?:(?:AU|Xcite)\s+)?Travels{_CARD}", "AU Traverse"),
        (r"\b(?:A\s?U|E\s?U)\s+(?:light|lite)(?=\s+(?:savings\s+)?account\b)", "AU Lite"),
        (r"\bIV(?=\s+(?:account|savings|debit)\b)", "Ivy"),
        (rf"\b(?:exide|excited?|xcite)\s+(?:s|as|a's){_CARD}", "Xcite Ace"),
        (r"\b(?:exide|excited?)(?=\s+(?:ace|ultra)\b)", "Xcite"),
        # "XEGO card" was answered with the fee of the Xcite card.
        (rf"\b(?:xego|exigo|ex[\s-]?ego|eggs?[\s-]?ego|ixico){_CARD}", "ixigo"),
        (r"\b(?:maternity|internity|entirety)(?=\s+(?:savings\s+)?account\b)", "Eternity"),
        (r"\b(?:BS[BVPD]D[\s-]?A|PSBDA)\b", "BSBDA"),
        (r"\bd[\s-]?(?:mart|mat)(?=\s+account\b)", "Demat"),
        (rf"\b(?:exide|excite){_CARD}", "Xcite"),
        (r"\b(?:zinith|jenith|zenit)\b", "Zenith"),
        # "Altura की annual fee" lost its first sound to "और". The bank has no Trust or Chit card.
        (
            r"और\s+(?:trust|chit|ट्रस्ट|चिट)(?=\s+(?:की|का|के|पर)\s+"
            r"(?:annual|late|foreign|cash|joining|finance)\b)",
            "और Altura",
        ),
        (rf"\b(?:beta|veta|vita){_CARD}", "Vetta"),
    )
)


def right_names(text: str) -> str:
    for heard, name in _MISHEARD:
        text = heard.sub(name, text)
    return text
