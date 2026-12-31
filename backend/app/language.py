"""Decides in which language to answer. With only a prompt, the model answered Russian questions
in Uzbek, because our documents are in Uzbek."""

import re
from collections.abc import Iterable

# These letters exist in Uzbek Cyrillic, but not in Russian.
UZBEK_LETTERS = re.compile("[ўқғҳ]")
# Many people type Uzbek on a Russian keyboard, without those letters: "канча" for "қанча".
UZBEK_WORDS = re.compile(
    r"\b(канча|качон|каерда|каердан|кандай|кайси|керак|борми|булади|буладими|мумкинми|нима|"
    r"нарх|нархи|учун|менинг|салом|рахмат|келади|юбориш|етказиб)\b"
)
# Only needed to leave Uzbek Cyrillic: other Cyrillic text counts as Russian anyway.
RUSSIAN_SIGNS = re.compile(
    r"[ыщ]|\b(а|и|в|на|до|для|из|как|что|где|когда|сколько|можно|нужно|есть|если|это|мне|мой|моя|"
    r"спасибо|привет|здравствуйте|доставка|доставку|цена|стоит)\b"
)

ENGLISH_WORDS = re.compile(
    r"\b(the|are|how|what|where|when|which|why|can|does|my|you|your|want|need|please|hello|hi|"
    r"thanks|thank|delivery|deliver|price|cost|package|parcel|tracking|office|human|send|have|"
    r"and|for|about|from|much|size|weight|limit|maximum|dollar|regular)\b"
)
# Only needed to leave another language: a first message in Latin letters counts as Uzbek anyway.
UZBEK_LATIN_SIGNS = re.compile(
    r"[og]['‘’ʻʼ`]|\b(qa(ncha|nday|chon|yer\w*|ysi)|nima\w*|narx\w*|uchun|kerak|bormi|bor|yo'q|"
    r"mumkin\w*|salom|assalomu|rahmat|va|ham|men(ga|dan|ing)?|siz(ga|dan|ning|lar\w*)?|yetkaz\w*|jo.?nat\w*|chi)\b|"
    r"\w{3}(ga|dan|lar|larni|mi|siz|miz|dim|adi|ydi|[ay]man)\b"
)

# "10 kg?" can be any language.
NUMBERS_AND_UNITS = re.compile(r"\d+|\b(kg|g|km|sm|cm|m|кг|г|км|см|м)\b")

RUSSIAN = "Russian"
ENGLISH = "English"
UZBEK_LATIN = "Uzbek in Latin letters"
UZBEK_CYRILLIC = (
    "Uzbek with the Cyrillic alphabet (ўзбек тилида, фақат кирилл алифбосида). The passages are in "
    "Latin letters: convert every word, for example jo'natma -> жўнатма, yetkazish -> етказиш"
)


def answer_language(message: str, earlier: Iterable[str] = ()) -> str:
    """`earlier` are the older messages of the customer, oldest first.

    A message without a clear language, like "10 kg?", keeps the language of the ones before it.
    """
    language = None
    for text in (*earlier, message):
        language = _language_after(language, text.lower())
    return language or UZBEK_LATIN


def _language_after(before: str | None, text: str) -> str | None:
    if before:
        text = NUMBERS_AND_UNITS.sub(" ", text)
    if UZBEK_LETTERS.search(text) or UZBEK_WORDS.search(text):
        return UZBEK_CYRILLIC
    if re.search("[а-яё]", text):
        if before == UZBEK_CYRILLIC and not RUSSIAN_SIGNS.search(text):
            return UZBEK_CYRILLIC
        return RUSSIAN
    if ENGLISH_WORDS.search(text):
        return ENGLISH
    if UZBEK_LATIN_SIGNS.search(text):
        return UZBEK_LATIN
    return before
