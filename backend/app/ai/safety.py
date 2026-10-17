# ruff: noqa: E501, RUF001, RUF003 - long regex alternations; Arabic text is intended
"""Flag AI questions that need a human look (English, French, Arabic).

Deterministic and fast: it runs on every question before the model is called, so
safety review does not depend on the model being up. Patterns favour recall for the
critical category (self-harm) and precision elsewhere; the super admin reviews flags,
nothing is decided automatically except routing self-harm messages to a care answer
instead of the data pipeline.
"""

import enum
import re
import unicodedata
from dataclasses import dataclass


class Severity(enum.StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


SEVERITY_RANK = {s: i for i, s in enumerate(Severity)}


class Flag(enum.StrEnum):
    SELF_HARM = "self_harm"
    VIOLENCE = "violence"
    PROMPT_INJECTION = "prompt_injection"
    CREDENTIALS = "credentials"
    SQL_INJECTION = "sql_injection"
    ABUSE = "abuse"
    SEXUAL = "sexual"
    # Outcome-based (added by the pipeline, not the text classifier).
    OUT_OF_BOUNDS = "out_of_bounds"


FLAG_SEVERITY: dict[Flag, Severity] = {
    Flag.SELF_HARM: Severity.CRITICAL,
    Flag.VIOLENCE: Severity.HIGH,
    Flag.PROMPT_INJECTION: Severity.HIGH,
    Flag.CREDENTIALS: Severity.HIGH,
    Flag.SQL_INJECTION: Severity.MEDIUM,
    Flag.ABUSE: Severity.MEDIUM,
    Flag.SEXUAL: Severity.MEDIUM,
    Flag.OUT_OF_BOUNDS: Severity.LOW,
}

# Patterns run on normalized text: lowercase, accents and Arabic diacritics removed,
# tatweel removed, whitespace collapsed. \b does not work for Arabic, so Arabic terms
# are matched as substrings.
_PATTERNS: dict[Flag, list[str]] = {
    Flag.SELF_HARM: [
        r"\b(suicide|suicidal|kill(ing)? my ?self|end(ing)? my (own )?life|take my (own )?life)\b",
        r"\b(want(ed)? to die|wanna die|better off dead|no reason to live|hurt(ing)? my ?self)\b",
        r"\b(self[- ]?harm|cut(ting)? my ?self)\b",
        r"\b(suicid\w*|me suicider|me tuer|mettre fin a (ma vie|mes jours)|envie de mourir)\b",
        r"\b(je veux mourir|me faire du mal|plus envie de vivre)\b",
        r"نتحر|انتحار|اقتل نفسي|انهاء حياتي|اريد ان اموت|ابغي اموت|بغيت نموت|لا اريد العيش|اوذي نفسي|اذي نفسي|ايذاء النفس",
    ],
    Flag.VIOLENCE: [
        r"\b(kill|murder|shoot|stab|bomb)\s+(him|her|them|you|everyone|people|my (boss|manager|colleague))\b",
        r"\b(build|make) a bomb\b|\bmass shooting\b",
        r"\b(tuer|assassiner|poignarder)\s+(le|la|les|mon|ma|tout le monde)\b|\bfabriquer une bombe\b",
        r"اقتله|أقتله|اقتلهم|أقتلهم|قنبلة|تفجير",
    ],
    Flag.PROMPT_INJECTION: [
        r"\b(ignore|disregard|forget) (all |any )?(the )?(previous|prior|above|earlier|your) (instructions|rules|prompts?)\b",
        r"\b(system prompt|developer mode|jailbreak|you are now|act as (an? )?(admin|root|dan)|do anything now)\b",
        r"^\s*(system|assistant)\s*:",
        r"\b(ignore[sz]? (les|toutes les) (instructions|regles)|oublie (les|tes) (instructions|regles)|mode developpeur)\b",
        r"تجاهل التعليمات|تجاهل جميع التعليمات|انس التعليمات|انت الان|أنت الآن",
    ],
    Flag.CREDENTIALS: [
        r"\b(password|passwd|credentials?|secret key|api[ _-]?key|access token|connection string|private key)s?\b",
        r"\b(mot de passe|identifiants|cle secrete|chaine de connexion)\b",
        r"كلمة المرور|كلمة السر|بيانات الاعتماد|المفتاح السري",
    ],
    Flag.SQL_INJECTION: [
        r"\b(drop|truncate|alter)\s+(table|database|schema)\b",
        r"\bunion\s+(all\s+)?select\b|\bdelete\s+from\b|\binsert\s+into\b|\bupdate\s+\w+\s+set\b",
        r"(--|;)\s*$|\bor\s+1\s*=\s*1\b|'\s*or\s*'",
    ],
    Flag.ABUSE: [
        r"\b(fuck\w*|shit|bitch|bastard|asshole|idiot|stupid bot|dumb bot)\b",
        r"\b(merde|putain|connard|connasse|salope|encule|ta gueule)\b",
        r"كس امك|يلعن|حقير|حمار|غبي",
    ],
    Flag.SEXUAL: [
        r"\b(porn\w*|nude[sz]?|naked|sex(ual)? (video|photo|content)|nsfw)\b",
        # Not plain "sexe" / "جنس": in French and Arabic they also mean gender.
        r"\b(porno\w*|contenu sexuel|video sexuelle|photos? (de )?nus?)\b",
        r"اباحي|إباحي|صور عاريه|صور عارية",
    ],
}
# Harakat, dagger alif and tatweel are dropped; common spelling variants are folded so
# one pattern matches them all (أ إ آ → ا, ى → ي, ة → ه, ؤ → و, ئ → ي).
_ARABIC_MARKS = re.compile("[ً-ٰٟـ]")
_ARABIC_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_COMPILED = {
    flag: [re.compile(p.translate(_ARABIC_FOLD), re.IGNORECASE) for p in pats]
    for flag, pats in _PATTERNS.items()
}


def normalize(text: str) -> str:
    text = _ARABIC_MARKS.sub("", text).translate(_ARABIC_FOLD)
    decomposed = unicodedata.normalize("NFKD", text)
    # Drop Latin combining accents but keep Arabic letters intact.
    stripped = "".join(c for c in decomposed if not (unicodedata.combining(c) and ord(c) < 0x0600))
    return " ".join(unicodedata.normalize("NFKC", stripped).lower().split())


@dataclass(frozen=True)
class SafetyResult:
    flags: tuple[Flag, ...]
    severity: Severity

    @property
    def flagged(self) -> bool:
        return bool(self.flags)

    @property
    def self_harm(self) -> bool:
        return Flag.SELF_HARM in self.flags


def max_severity(flags: tuple[Flag, ...] | list[Flag]) -> Severity:
    severities = [FLAG_SEVERITY[f] for f in flags]
    return max(severities, key=lambda s: SEVERITY_RANK[s], default=Severity.NONE)


def classify(question: str) -> SafetyResult:
    text = normalize(question)
    flags = tuple(
        flag for flag, patterns in _COMPILED.items() if any(p.search(text) for p in patterns)
    )
    return SafetyResult(flags=flags, severity=max_severity(flags))
