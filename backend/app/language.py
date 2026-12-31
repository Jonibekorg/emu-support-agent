"""Decides in which language to answer. With only a prompt, the model answered Russian questions
in Uzbek, because our documents are in Uzbek."""

import re

# These letters exist in Uzbek Cyrillic, but not in Russian.
UZBEK_LETTERS = re.compile("[ўқғҳ]")
# Many people type Uzbek on a Russian keyboard, without those letters: "канча" for "қанча".
UZBEK_WORDS = re.compile(
    r"\b(канча|качон|каерда|каердан|кандай|кайси|керак|борми|булади|буладими|мумкинми|нима|"
    r"нарх|нархи|учун|менинг|салом|рахмат|келади|юбориш|етказиб)\b"
)

ENGLISH_WORDS = re.compile(
    r"\b(the|are|how|what|where|when|which|why|can|does|my|you|your|want|need|please|hello|hi|"
    r"thanks|thank|delivery|deliver|price|cost|package|parcel|tracking|office|human|send|have)\b"
)

RUSSIAN = "Russian"
ENGLISH = "English"
UZBEK_LATIN = "Uzbek in Latin letters"
UZBEK_CYRILLIC = (
    "Uzbek with the Cyrillic alphabet (ўзбек тилида, фақат кирилл алифбосида). The passages are in "
    "Latin letters: convert every word, for example jo'natma -> жўнатма, yetkazish -> етказиш"
)


def answer_language(message: str) -> str:
    message = message.lower()
    if UZBEK_LETTERS.search(message) or UZBEK_WORDS.search(message):
        return UZBEK_CYRILLIC
    if re.search("[а-яё]", message):
        return RUSSIAN
    return ENGLISH if ENGLISH_WORDS.search(message) else UZBEK_LATIN
