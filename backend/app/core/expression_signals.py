"""Conservative English expression rules for request-local aggregate counts."""

import re
from collections.abc import Sequence

# A quoted span becomes one marker before sentence splitting, even if it contains punctuation.
_QUOTES = re.compile(r'"[^"]*(?:"|$)|(?<!\w)\'(?=\S).*?\'(?!\w)')
_SMART_QUOTES = str.maketrans("‘’“”", "''\"\"")
_SENTENCES = re.compile(r"[^.!?;]+[.!?;]?")
_CLAUSES = re.compile(r"\s*(?:,|\b(?:and|but|yet|so)\b)\s*(?=i\b)")
_UNCERTAIN_CONTEXT = re.compile(
    r"\b(?:if|unless|suppos(?:e|ing)|assum(?:e|ing)|imagin(?:e|ing)|wish|hypothetically|"
    r"pretend(?:ed|ing)?|according to|for example|in theory|actually not)\b"
)
_REPORTING = re.compile(
    r"\b(?:said|says?|told|tells|ask(?:s|ed)|claim(?:s|ed)|wrote|writes|mention(?:s|ed)|report(?:s|ed)|quoted)\b"
)

_SELF_STATE = r"i (?:am feeling|was feeling|have been|am|was|feel|felt) (?:very |really |quite |so |a little )?"
_EMOTIONS = {
    label: re.compile(_SELF_STATE + words + r"\b")
    for label, words in {
        "worry": r"(?:worried|concerned)", "excitement": r"excited", "frustration": r"frustrated",
        "confidence": r"confident", "curiosity": r"curious",
    }.items()
}
_NEED = r"i (?:need|would like) (?:(?:some|more) )?"
_REQUEST = r"(?:can|could|would|will) (?:you|anyone|someone) (?:please )?"
_NEEDS = {
    "information": re.compile(_NEED + r"(?:information|details|clarification)(?: (?:about|on|regarding|for)\b|$)"),
    "guidance": re.compile(_NEED + r"(?:guidance|advice)(?: (?:about|on|with|for)\b|$)"),
    "support": re.compile(_NEED + r"(?:help|support|assistance)(?: (?:with|to|for|on|in)\b|$)"),
}
_DIRECT_REQUESTS = {
    "information": re.compile(_REQUEST + r"(?:tell me|explain|clarify)\b"),
    "guidance": re.compile(_REQUEST + r"(?:advise me|guide me|give me (?:some )?(?:advice|guidance))\b"),
    "support": re.compile(_REQUEST + r"(?:help me|support me|assist me)\b"),
}
_EXPERIENCE = re.compile(
    r"i (?:applied (?:for|to)|attended|completed|contacted|finished|installed|joined|learned|left|"
    r"met|moved|opened|practiced|received|rewrote|started|submitted|tried|used(?! to\b)|visited|waited|worked|"
    r"was (?:learning|using|waiting|working))\b"
)


def aggregate_expression_signals(texts: Sequence[str]) -> dict:
    emotions = dict.fromkeys(_EMOTIONS, 0)
    needs = dict.fromkeys(_NEEDS, 0)
    experience_count = 0
    for text in texts:
        normalized = _QUOTES.sub(" \0 ", text.translate(_SMART_QUOTES)).casefold()
        normalized = re.sub(r"\bi'm\b", "i am", normalized)
        normalized = re.sub(r"\bi'd like\b", "i would like", normalized)
        marked_emotions = set()
        marked_needs = set()
        reported_experience = False
        for match in _SENTENCES.finditer(normalized):
            sentence = " ".join(match.group().split())
            if "\0" in sentence or _UNCERTAIN_CONTEXT.search(sentence):
                continue
            question = sentence.endswith("?")
            for clause in _CLAUSES.split(sentence.rstrip(".?!;")):
                clause = clause.strip(" ,")
                if question:
                    marked_needs.update(key for key, rule in _DIRECT_REQUESTS.items() if rule.match(clause))
                else:
                    marked_emotions.update(key for key, rule in _EMOTIONS.items() if rule.match(clause))
                    marked_needs.update(key for key, rule in _NEEDS.items() if rule.match(clause))
                    reported_experience |= _EXPERIENCE.match(clause) is not None
                # A later coordinated clause could still be inside the attributed account.
                if _REPORTING.search(clause):
                    break
        for label in marked_emotions:
            emotions[label] += 1
        for label in marked_needs:
            needs[label] += 1
        experience_count += reported_experience
    return {
        "submitted_texts": len(texts), "emotions": emotions, "needs": needs,
        "experiences": {"reported": experience_count},
    }


_TR_FOLD = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
    "â": "a", "î": "i", "û": "u",
})


def _bilingual_fold(text: str) -> str:
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    return lowered.translate(_TR_FOLD)


_HISSIYAT_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "experience",
        re.compile(
            r"\b(?:"
            # Turkish STRICT 1st-person lived-experience & personal-observation forms (never 3rd-person news verbs!)
            r"denedim|denedik|deniyorum|deniyoruz|kullandim|kullandik|kullaniyorum|kullaniyoruz|"
            r"yasadim|yasadik|yasiyorum|yasiyoruz|gordum|gorduk|goruyorum|goruyoruz|"
            r"izledim|izledik|izliyorum|izliyoruz|izlemis oldum|izlemis olduk|gittim|gittik|gidiyorum|gidiyoruz|"
            r"geldim|geldik|katildim|katildik|okudum|okuduk|dinledim|dinledik|"
            r"bindim|bindik|gectim|gectik|kaldim|kaldik|aldim|aldik|"
            r"fark ettim|fark ettik|sahit oldum|sahit olduk|karsilastim|karsilastik|"
            r"test ettim|test ettik|bizzat|sahsen|kendi gozlerimle|"
            r"(?:benim|kendi) deneyim\w*|tecrube(?:m|miz|lerim)\b|"
            r"her gun kullaniyor\w*|ilk kez (?:denedim|gordum|izledim|kullandim|gittim|bindim)|"
            # English STRICT 1st-person or explicit personal/live observation (never bare schedule/wire nouns!)
            r"i(?:'ve| have)? (?:tried|used|experienced|watched|attended|visited|built|tested|"
            r"worked with|bought|switched|completed|noticed|saw|seen|heard|witnessed|"
            r"drove|ridden|commuted|lived|stayed|walked|flew|took)|"
            r"we(?:'ve| have)? (?:tried|used|experienced|watched|attended|visited|tested|noticed|saw|seen|witnessed)|"
            r"(?:i am|i'm|we are|we're|i was|we were) (?:watching|using|testing|trying|visiting|staying|living|commuting|attending)|"
            r"watched\b|watching (?:him|her|them|it|the|kimi|this|live)\b|saw (?:him|her|them|it|kimi)\b|"
            r"my experience|in my experience|our experience|personally|hands[- ]on|"
            r"from my own|saw it live|watched it live|been using|daily driver"
            r")\b"
        ),
    ),
    (
        "need_question",
        re.compile(
            r"\?|"
            r"\b(?:"
            # Turkish genuine inquiry, advice-seeking & question phrases
            # Note: `soru` strictly excludes `sorusturma` (investigation), `sorun` (problem), `sorumlu` (responsible)!
            r"acaba|sizce|nasil\b|nereden\b|nereye\b|hangisi\b|"
            r"bilen var mi|var mi\b|olur mu\b|mumkun mu\b|degil mi\b|gelir mi\b|yapilir mi\b|"
            r"soru(?:m|nuz|lar\w*|su|yu|ya)\b|"
            r"oneri(?:niz|si|ler\w*)?\b|tavsiye(?:niz|si|ler\w*)?\b|yardim(?:ci)?\b|"
            r"(?:bilgi|tavsiye|oneri|yardim)\s+(?:ariyorum|lazim|ihtiyacim|istiyorum)\b|"
            r"merak ediyor\w*|ne dusunuyorsunuz|fikri olan|"
            # English genuine inquiry, curiosity & advice-seeking phrases (NEVER bare 'i need' / 'need to'!)
            r"anyone know|does anyone|can anyone|could someone|anybody know|"
            r"looking for (?:a|an|some|advice|recommendations?|tips|help|info)|"
            r"any recommendations?|any tips|any advice|need (?:help|advice|guidance|info|information)\b|"
            r"wonder(?:ing)? (?:if|whether|how|why|what|when)|curious (?:if|whether|how|why|about|to see)|"
            r"how (?:do|can|should|does) (?:i|you|we|he|she|they|his|this)|should (?:i|we|they|he|she)\b|eli5"
            r")\b"
        ),
    ),
    (
        "concern_critique",
        re.compile(
            r"\b(?:"
            # Turkish concern, critique, friction & risk cues
            # Note: `kaza` strictly excludes `kazan/kazani/kazandi/kazanc` (boiler / win / gain)!
            # Note: `zam` strictly excludes `zaman` (time)! `sorun` strictly excludes `sorusturma`!
            r"endise\w*|kaygi\w*|sorun(?:u|lar\w*|lu)?\b|problem\w*|hata(?:si|lar\w*|li)?\b|"
            r"kaza(?:lar\w*|da|dan|ya|yi|si|sinda|sindan|nin)?\b|"
            r"kotu\b|berbat\b|zayif\b|yetersiz\w*|yanlis\b|pahali\b|fahis\b|"
            r"zam(?:lar\w*|mi|dan|ma)?\b|enflasyon\w*|kriz(?:i|de|den|ler\w*)?\b|"
            r"kalabalik\b|gecik(?:me\w*|ti|iyor)\b|tehlike\w*|risk(?:i|li|ler\w*)?\b|"
            r"elestir\w*|sikayet\w*|maalesef\b|yazik\b|uzucu\b|uzuldum\b|korkuyor\w*|"
            r"baski\b|skandal\w*|rezalet\w*|bozuk\b|calismiyor\b|hayal kirikligi|"
            r"sacma\w*|suphe(?:li|m)?\b|abartil\w*|istikrarsiz\w*|kaos\b|magdur\w*|"
            r"boykot\w*|almiyoruz\b|almayin\b|"
            # English concern, critique, friction & risk cues
            r"worr(?:y|ied|ies|ying)\b|concern(?:ed|s|ing)?\b|problem(?:s|atic)?\b|"
            r"broken\b|terrible\b|awful\b|horrible\b|overpriced\b|expensive\b|dangerous\b|"
            r"disappoint(?:ed|ing|ment)\b|critici(?:sm|ze|zed|zing)\b|critique\b|"
            r"frustrat(?:ed|ing|ion)\b|unfortunately\b|mistake(?:s)?\b|blunder\b|"
            r"unacceptable\b|scam\b|unsafe\b|flaw(?:ed|s)?\b|complaint(?:s)?\b|"
            r"worse\b|worst\b|skeptic(?:al)?\b|doubt(?:s|ful)?\b|"
            r"overrated\b|overhyped\b|too early\b|rushed\b|inconsistent\b|"
            r"struggl(?:e|ed|es|ing)\b|crashed\b|spun out\b|unfair\b|controvers(?:y|ial)\b|"
            r"chaos\b|chaotic\b|disaster\b|shame\b|annoy(?:ed|ing)\b|afraid\b|risky\b"
            r")\b"
        ),
    ),
    (
        "positive_support",
        re.compile(
            r"\b(?:"
            # Turkish positive, appreciation & endorsement cues (excluding neutral wire verbs like 'kazandi'!)
            r"harika\b|super\b|mukemmel\b|muhtesem\b|sahane\b|etkileyici\b|inanilmaz\b|"
            r"olaganustu\b|cok iyi\b|cok guzel\b|gayet iyi\b|basarili\b|buyuk basari\b|"
            r"hak etti\w*|tebrik\w*|alkis\w*|gurur\w*|destekliyor\w*|umut verici\b|umutlu\w*|"
            r"sevindim\b|bayildim\b|begendim\b|begeniyorum\b|memnun\w*|faydali\b|yararli\b|"
            r"tesekkur\w*|helal olsun\b|bravo\b|keyifli\b|heyecan verici\b|"
            r"gelecek vaat\b|yetenekli\b|efsane\b|"
            r"gogsum kabariyor\w*|gurur duyuyor\w*|gururumuz\b|cok iyi top oynad\w*|"
            r"tebrik ediyor\w*|ayricalik\b|ayricaligi\b|utanmasam\s+\w*\s*aglicam\b|"
            # English positive, appreciation & endorsement cues
            r"great\b|awesome\b|amazing\b|love(?:d|s)?\b|impressive\b|impressed\b|"
            r"congrat(?:s|ulations)\b|proud\b|excited\b|exciting\b|helpful\b|excellent\b|"
            r"promising\b|glad\b|fantastic\b|brilliant\b|wonderful\b|thank(?:s|ful)\b|"
            r"appreciate\b|well done\b|enjoy(?:ed|able)\b|incredible\b|unbelievable\b|"
            r"superb\b|stellar\b|phenomenal\b|deserved\b|deserves\b|huge fan\b|"
            r"masterclass\b|goat\b|talent(?:ed)?\b|future champion\b|outstanding\b|remarkable\b|"
            r"excellent game\b|not of this earth\b|incredibly proud\b|genuinely happy\b|"
            r"overdeliver(?:ed|s|ing)?\b|exceeded expectations\b|"
            r"top two\b.{0,35}\bnot second\b|just gets better and better\b|exceptionally gifted\b"
            r")\b"
        ),
    ),
)


# Third-person press-conference / interview / clickbait-headline reporting phrases that must NOT
# trigger genuine human `need_question` or `concern_critique` in lexical_v1.
_PRESS_QA_REPORTING_RE = re.compile(
    r"(?:"
    r"\bsorular(?:i|ini|a|indan)?\s+(?:yanitla\w*|cevapla\w*|gecistir\w*)|"
    r"\bsoru(?:su|sunu|suna|ya|yu)\s+(?:yanit\w*|cevap\w*)|"
    r"\b(?:o|bu|su)\s+soruya\b|"
    r"\bsoru\s+uzerine\b|"
    r"\b(?:krizi|sok|ayrilik|transfer|veda|gerilim|kavga|skandal)\s+mi\s*\?|"
    r"(?:^|[.!?:\n]\s*)thoughts\s*\?\s*$|"
    r"\banswered\s+(?:the\s+)?questions?|\bresponded\s+to\s+(?:the\s+)?questions?|"
    r"\btook\s+questions?|\bfielded\s+questions?|\bwhen\s+asked\s+about\b"
    r")",
    re.IGNORECASE,
)

_PRESS_CRITIQUE_REPORTING_RE = re.compile(
    r"\b(?:"
    r"elestiriler(?:e|ine|i|ini)\s+(?:yanit\w*|cevap\w*|karsi\b)|"
    r"elestiri(?:ye|sine)\s+(?:yanit\w*|cevap\w*)|"
    r"krizi\s+mi\s*\?|"
    r"responded\s+to\s+criticism|addressed\s+criticism"
    r")",
    re.IGNORECASE,
)

# Emotional indecision / ambivalence expressions that belong in Neutral / Mixed rather than
# `need_question` (information/advice seeking), unless paired with an explicit factual/help question.
_EMOTIONAL_INDECISION_RE = re.compile(
    r"\b(?:"
    r"(?:still\s+)?don['’]?t\s+know\s+(?:how\s+i\s+feel|what\s+to\s+think|what\s+to\s+feel)|"
    r"(?:still\s+)?not\s+sure\s+(?:how\s+i\s+feel|what\s+to\s+think|about\s+(?:this|it))|"
    r"still\s+undecided|mixed\s+feelings|on\s+the\s+fence|torn\s+between|"
    r"can['’]?t\s+decide\s+(?:how\s+i\s+feel|what\s+to\s+think)|"
    r"ne\s+hissedecegimi\s+bilmiyorum|ne\s+dusunecegimi\s+bilmiyorum|ne\s+diyecegimi\s+bilmiyorum|"
    r"kararsizim|emin\s+degilim|kafam\s+karisik|iki\s+arada\s+kaldim"
    r")\b",
    re.IGNORECASE,
)
_EXPLICIT_HELP_OR_QUESTION_RE = re.compile(
    r"\?|"
    r"\b(?:"
    r"anyone\s+know|does\s+anyone|can\s+anyone|could\s+someone|anybody\s+know|"
    r"any\s+(?:advice|tips|recommendations?)|need\s+(?:help|advice|guidance|info|information)|"
    r"looking\s+for\s+(?:advice|recommendations?|tips|help|info)|"
    r"bilen\s+var\s+mi|yardim(?:ci)?|tavsiye(?:niz)?|oneri(?:niz)?|sizce|nereden|hangisi"
    r")\b",
    re.IGNORECASE,
)


def is_pure_emotional_indecision(text: str) -> bool:
    """Return True if text expresses emotional ambivalence/indecision without asking a factual/help question."""
    folded = _bilingual_fold(text)
    if not _EMOTIONAL_INDECISION_RE.search(folded):
        return False
    return not bool(_EXPLICIT_HELP_OR_QUESTION_RE.search(folded))


_NEGATED_POSITIVE_RE = re.compile(
    r"\b(?:"
    r"(?:not|never|hardly|barely|isn['’]?t|wasn['’]?t|aren['’]?t|weren['’]?t|don['’]?t|didn['’]?t|doesn['’]?t|ain['’]?t)"
    r"\s+(?:because\s+it['’]?s\s+|that\s+it['’]?s\s+|really\s+|very\s+|so\s+|a\s+|an\s+|particularly\s+|actually\s+){0,3}"
    r"(?:good|great|awesome|amazing|love(?:d|s)?|impressive|impressed|proud|excited|exciting|helpful|excellent|"
    r"promising|glad|fantastic|brilliant|wonderful|enjoy(?:ed|able)?|incredible|superb|stellar|phenomenal|deserved|deserves|outstanding|remarkable)|"
    r"(?:harika|super|mukemmel|muhtesem|sahane|etkileyici|iyi|guzel|basarili|faydali|yararli|memnun|umutlu|keyifli|yetenekli)\s+degil\w*|"
    r"begenmedim|begenmiyorum|sevmedim|sevmiyorum|memnun\s+kalmadim|desteklemiyorum"
    r")\b",
    re.IGNORECASE,
)


def classify_hissiyat_dimensions(text: str) -> list[str]:
    """Conservative high-precision offline/no-AI fallback classifier (multi-label, TR+EN)."""
    # Strip quoted speech spans before lexical stance matching so author stance takes precedence over quotes.
    unquoted = _QUOTES.sub(" ", text.translate(_SMART_QUOTES))
    folded = _bilingual_fold(unquoted)
    question_folded = _PRESS_QA_REPORTING_RE.sub(" ", folded)
    question_folded = _EMOTIONAL_INDECISION_RE.sub(" ", question_folded)
    critique_folded = _PRESS_CRITIQUE_REPORTING_RE.sub(" ", folded)
    positive_folded = _NEGATED_POSITIVE_RE.sub(" ", folded)
    pure_indecision = is_pure_emotional_indecision(text)
    matched: list[str] = []
    for dim_id, pattern in _HISSIYAT_RULES:
        if dim_id == "need_question":
            if pure_indecision:
                continue
            target = question_folded
        elif dim_id == "concern_critique":
            target = critique_folded
        elif dim_id == "positive_support":
            target = positive_folded
        else:
            target = folded
        if pattern.search(target):
            matched.append(dim_id)
    if _NEGATED_POSITIVE_RE.search(folded) and "concern_critique" not in matched:
        matched.append("concern_critique")
    return matched


def hissiyat_profile(texts: Sequence[str]) -> dict:
    """Compute a 4-dimension bilingual Hissiyat profile over anonymized texts (no single fake sentiment score)."""
    counts = {dim_id: 0 for dim_id, _ in _HISSIYAT_RULES}
    unclassified = 0
    for text in texts:
        matched = classify_hissiyat_dimensions(text)
        if not matched:
            unclassified += 1
        for dim_id in matched:
            counts[dim_id] += 1
    total = len(texts)
    dimensions = [
        {
            "id": dim_id,
            "count": counts[dim_id],
            "share_percent": round(counts[dim_id] / total * 100, 1) if total > 0 else 0.0,
        }
        for dim_id, _ in _HISSIYAT_RULES
    ]
    neutral_pct = round(unclassified / total * 100, 1) if total > 0 else 0.0
    return {
        "total_analyzed": total,
        "multi_label": True,
        "unclassified_count": unclassified,
        "neutral_informational_count": unclassified,
        "neutral_informational_percent": neutral_pct,
        "dimensions": dimensions,
    }
