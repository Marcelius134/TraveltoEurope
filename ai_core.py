"""The AI assistant's logic. No Flask and no FastAPI in this file.

Two jobs:

1. parse_sentence(): turn a sentence such as "warm and quiet by the sea in
   May, within 1500 km of Istanbul" into the choices the filter panel
   understands (filters, month, starting city, distance, countries).
2. explain_region(): write a short, friendly "why does this region fit?" text.

Both ask a language model first. When there is no API key, the network is
down or the model answers with nonsense, they fall back to plain keyword rules
and a template, so the app (and the demo) keeps working. Whatever the model
says is checked against matcher.py before it reaches the page: the model can
suggest, but only valid filters, months, cities and country codes get through.

The model is reached through an "OpenAI-compatible" chat endpoint. Gemini,
Groq, OpenAI and others all offer one, so changing provider means changing
three lines in .env (see env.example).
"""
import json
import os
import re
import time
import unicodedata

import requests

import matcher

# ---------- Settings ----------

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
REQUEST_TIMEOUT_S = 20   # one try
TOTAL_TIMEOUT_S = 30     # all tries together; Flask waits 35 seconds
BUSY_STATUSES = (429, 500, 502, 503, 504)
RETRIES = 2
RETRY_WAIT_S = 1.5
MAX_TEXT_LENGTH = 500


def settings():
    """Read the AI settings from the environment each time (tests change them)."""
    return {
        "api_key": os.environ.get("AI_API_KEY", "").strip(),
        "base_url": os.environ.get("AI_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/"),
        "model": os.environ.get("AI_MODEL", DEFAULT_MODEL).strip(),
        "effort": os.environ.get("AI_REASONING_EFFORT", "").strip().lower(),
    }


def llm_configured():
    return bool(settings()["api_key"])


class AIError(RuntimeError):
    """The language model could not be reached or answered badly."""


# ---------- Talking to the model ----------

def _chat(system, user, json_mode, temperature):
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    return _complete(messages, json_mode, temperature)


def _complete(messages, json_mode, temperature):
    """Send a list of {"role", "content"} messages and return the model's text."""
    config = settings()
    if not config["api_key"]:
        raise AIError("No AI_API_KEY is set.")
    body = {"model": config["model"], "messages": messages}
    if config["model"].startswith("gemini-3"):
        # Gemini 3 models think before they answer, and by default long enough
        # to run into the timeout. "low" is Google's advice for live chat.
        # They no longer take a temperature.
        body["reasoning_effort"] = config["effort"] or "low"
    else:
        body["temperature"] = temperature
        if config["effort"]:
            body["reasoning_effort"] = config["effort"]
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    response = None
    deadline = time.monotonic() + TOTAL_TIMEOUT_S
    for attempt in range(RETRIES + 1):
        try:
            response = requests.post(
                config["base_url"] + "/chat/completions",
                headers={"Authorization": "Bearer " + config["api_key"]},
                json=body,
                timeout=max(1, min(REQUEST_TIMEOUT_S, deadline - time.monotonic())),
            )
        except requests.RequestException as error:
            raise AIError("Could not reach the AI provider: " + type(error).__name__) from error
        if response.status_code not in BUSY_STATUSES or attempt == RETRIES or time.monotonic() + RETRY_WAIT_S >= deadline:
            break
        time.sleep(RETRY_WAIT_S)  # the provider is busy right now: wait a moment, then ask again
    if response.status_code != 200:
        raise AIError("The AI provider answered with status %d." % response.status_code)
    try:
        return response.json()["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise AIError("The AI provider's answer had an unexpected shape.") from error


def chat_json(system, user):
    """Ask for a JSON object and return it as a dict."""
    return parse_json_object(_chat(system, user, json_mode=True, temperature=0))


def chat_json_messages(messages, temperature=0.3):
    """Like chat_json, for a whole conversation (system message first)."""
    return parse_json_object(_complete(messages, json_mode=True, temperature=temperature))


def chat_text(system, user):
    return _chat(system, user, json_mode=False, temperature=0.4).strip()


def parse_json_object(text):
    """Find the JSON object in a model answer, even inside a ```json fence."""
    text = re.sub(r"```(?:json)?", "", text or "")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AIError("The AI answer held no JSON object.")
    try:
        value = json.loads(text[start:end + 1])
    except ValueError as error:
        raise AIError("The AI answer was not valid JSON.") from error
    if not isinstance(value, dict):
        raise AIError("The AI answer was not a JSON object.")
    return value


# ---------- Text helpers ----------

def fold(text):
    """Lower-case and strip accents, so "İzmir", "Izmir" and "izmir" are alike.

    Also makes Turkish letters plain: ı->i, ş->s, ç->c, ğ->g, ö->o, ü->u.
    """
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return text.replace("ı", "i")


def _country_names(regions):
    names = {}
    for region in regions:
        names[region["country"]] = region["country_name"]
    return names


# ---------- Checking what the model (or the rules) produced ----------

def sanitize_choices(raw, regions):
    """Turn any dict into choices the page can apply. Never raises.

    Keeps only known filters with level low/medium/high, a month from 1 to 12,
    a known starting city, a distance in range (rounded to the slider step)
    and known country codes. Everything else is dropped.
    """
    raw = raw if isinstance(raw, dict) else {}

    filters = {}
    given = raw.get("filters")
    if isinstance(given, dict):
        for name, level in given.items():
            if name in matcher.FILTERS and isinstance(level, str) and level.lower() in matcher.LEVEL_BANDS:
                filters[name] = level.lower()

    month = raw.get("month")
    if isinstance(month, str) and month.strip().isdigit():
        month = int(month)
    if isinstance(month, float) and month.is_integer():
        month = int(month)
    if isinstance(month, bool) or not isinstance(month, int) or not 1 <= month <= 12:
        month = None

    origin = raw.get("origin")
    origin = origin.lower() if isinstance(origin, str) and origin.lower() in matcher.ORIGINS else None

    max_km = raw.get("max_km", raw.get("maxKm"))
    if isinstance(max_km, str):
        try:
            max_km = float(max_km)
        except ValueError:
            max_km = None
    if isinstance(max_km, bool) or not isinstance(max_km, (int, float)):
        max_km = None
    if max_km is not None:
        step = matcher.DISTANCE_STEP_KM
        max_km = round(max_km / step) * step
        max_km = max(matcher.DISTANCE_MIN_KM, min(matcher.DISTANCE_MAX_KM, max_km))
        if origin is None:
            origin = "istanbul"  # a distance needs a starting point; the app is for travellers from Turkey

    known = _country_names(regions)
    countries = []
    given = raw.get("countries")
    if isinstance(given, list):
        for code in given:
            if isinstance(code, str) and code.upper() in known and code.upper() not in countries:
                countries.append(code.upper())

    return {"filters": filters, "month": month, "origin": origin, "maxKm": max_km, "countries": countries}


def is_empty(choices):
    return not (choices["filters"] or choices["month"] or choices["origin"] or choices["countries"])


def describe_choices(choices, regions):
    """The short phrases shown to the visitor: what the assistant understood."""
    phrases = []
    for name, level in choices["filters"].items():
        spec = matcher.FILTERS[name]
        phrases.append(spec["levels"][level] + " (" + spec["label"].lower() + ")")
    if choices["month"]:
        phrases.append(matcher.MONTH_NAMES[choices["month"] - 1])
    if choices["origin"]:
        city = matcher.ORIGINS[choices["origin"]]["label"]
        if choices["maxKm"]:
            phrases.append("within {:,} km of {}".format(choices["maxKm"], city))
        else:
            phrases.append("from " + city)
    if choices["countries"]:
        names = _country_names(regions)
        phrases.append(", ".join(names.get(code, code) for code in choices["countries"]))
    return phrases


# ---------- Reading a sentence with keyword rules (no AI) ----------

# Words are written without accents (see fold). Each pattern starts at a word
# start, so Turkish endings such as "sicakta" still match "sicak".
FILTER_WORDS = {
    "temperature": {
        "high": r"hot\b|warm|sunny|sun\b|heat|tropical|sicak|gunes",
        "medium": r"mild|moderate temp|ilimli|ilik|not (?:too |very )?(?:hot|warm)|(?:cok )?sicak (?:olmayan|olmayacak|olmasin|degil)",
        "low": r"cold|cool\b|chilly|snow|freez|soguk|serin|kar\b|karli",
    },
    "rainfall": {
        "low": r"dry\b|no rain|rain-?free|kurak|yagmursuz|yagmur yok|yagmur yagmasin",
        "high": r"rain|wet\b|stormy|yagmur|yagisli|nemli",
    },
    "coast": {
        "high": r"sea\b|seaside|beach|coast|ocean|island|mediterranean|aegean|swim|deniz|plaj|kiyi|sahil|ada\b|adalar|akdeniz|ege\b",
        "low": r"inland|ic bolge|ic kesim|denize uzak|denizsiz",
    },
    "nature": {
        "high": r"mountain|hik(?:e|ing)|trek|wild|nature|forest|national park|outdoor|alps|dag\b|daglar|dagli|doga|orman|yuruyus|milli park",
        "low": r"city break|urban|built-?up|sehir tatili|sehir turu|kentsel",
    },
    "historic": {
        "high": r"histor|ancient|cultur|museum|castle|heritage|monument|architect|old town|tarih|kultur|muze|antik|kale\b|miras",
    },
    "crowd": {
        "low": r"quiet|peaceful|calm|relax|secluded|tranquil|uncrowded|crowd-?free|not (?:too )?(?:crowded|busy|touristy)|off the beaten|sakin|huzur|sessiz|dingin|kalabalik degil|kalabalik olmayan|kalabaliksiz|turistik degil",
        "high": r"busy|lively|crowded|popular|vibrant|nightlife|party|touristy|kalabalik|hareketli|canli|eglence",
    },
}

MONTH_WORDS = [
    r"january|jan\b|ocak", r"february|feb\b|subat", r"march|mart", r"april|nisan",
    r"(?:in|during|around|early|late|mid|of|for)\s+may\b|^may\b|\bmay\s+(?:holiday|trip|vacation)|mayis",
    r"june|haziran", r"july|temmuz", r"august|agustos", r"september|sept?\b|eylul",
    r"october|ekim", r"november|kasim", r"december|aralik",
]
SEASON_WORDS = [  # (pattern, the middle month of the season)
    (r"summer|yaz\b|yazin|yazlik", 7),
    (r"winter|kis\b|kisin|kislik", 1),
    (r"spring|ilkbahar", 4),
    (r"autumn|sonbahar|(?:in|this|next) fall\b", 10),
]

COUNTRY_ALIASES = {
    "uk": "UK", "britain": "UK", "england": "UK", "scotland": "UK", "wales": "UK",
    "ingiltere": "UK", "birlesik krallik": "UK", "czech": "CZ", "holland": "NL",
    "italya": "IT", "ispanya": "ES", "yunanistan": "EL", "hirvatistan": "HR",
    "fransa": "FR", "portekiz": "PT", "almanya": "DE", "avusturya": "AT",
    "isvicre": "CH", "norvec": "NO", "isvec": "SE", "finlandiya": "FI",
    "danimarka": "DK", "hollanda": "NL", "belcika": "BE", "polonya": "PL",
    "cekya": "CZ", "cek cumhuriyeti": "CZ", "macaristan": "HU", "romanya": "RO",
    "bulgaristan": "BG", "arnavutluk": "AL", "karadag": "ME", "kibris": "CY",
    "izlanda": "IS", "irlanda": "IE", "sirbistan": "RS", "slovenya": "SI",
    "slovakya": "SK", "estonya": "EE", "letonya": "LV", "litvanya": "LT",
    "makedonya": "MK", "luksemburg": "LU",
}
# Places the app does not cover. The language model does this better; this is the fallback.
OUTSIDE_EUROPE = (
    r"central asia|orta asya|\basia\b|\basya|kazakh|kazak|uzbek|ozbek|japan|japonya|china|\bcin\b|india|hindistan"
    r"|america|amerika|\busa\b|canada|kanada|africa|afrika|australia|avustralya|dubai|thailand|tayland|maldiv|bali"
)

# Turkey is only picked up from phrases like "in Turkey" or "Türkiye'de" (see
# parse_with_rules), never from the bare word: "from Turkey" must not limit the
# search to Turkish regions.
SKIP_COUNTRIES = {"TR"}


def _earliest(patterns, text):
    """Of several {key: regex}, the key whose match starts first (longest on a tie)."""
    best = None
    for key, pattern in patterns.items():
        match = re.search(r"\b(?:" + pattern + ")", text)
        if match:
            rank = (match.start(), -(match.end() - match.start()))
            if best is None or rank < best[0]:
                best = (rank, key)
    return best[1] if best else None


def parse_with_rules(text, regions):
    """Read a sentence with keyword rules. Returns raw choices (not yet sanitised)."""
    text = fold(text)
    raw = {"filters": {}, "countries": []}
    outside = re.search(OUTSIDE_EUROPE, text)
    if outside:
        raw["outside_europe"] = outside.group(0)

    for name, levels in FILTER_WORDS.items():
        level = _earliest(levels, text)
        if level:
            raw["filters"][name] = level

    months = {number + 1: pattern for number, pattern in enumerate(MONTH_WORDS)}
    month = _earliest({str(number): pattern for number, pattern in months.items()}, text)
    if month:
        raw["month"] = int(month)
    else:
        season = _earliest({str(number): pattern for pattern, number in SEASON_WORDS}, text)
        if season:
            raw["month"] = int(season)

    origin = _earliest({name: name for name in matcher.ORIGINS}, text)
    if origin:
        raw["origin"] = origin
    distance = re.search(r"(\d[\d.,]*)\s*(?:km|kilomet)", text)
    if distance:
        digits = re.sub(r"[.,](?=\d{3}\b)", "", distance.group(1)).replace(",", ".")
        try:
            raw["max_km"] = float(digits)
        except ValueError:
            pass

    names = {fold(name): code for code, name in _country_names(regions).items()}
    names.update(COUNTRY_ALIASES)
    found = {}  # code -> where in the sentence it was first named
    for name, code in names.items():
        if code in SKIP_COUNTRIES:
            continue
        end = r"\b" if len(name) <= 3 else ""
        match = re.search(r"\b" + re.escape(name) + end, text)
        if match and match.start() < found.get(code, len(text) + 1):
            found[code] = match.start()
    inside_turkey = re.search(r"\bturkiye(?:'?(?:de|da|deki)\b|\s+(?:ici|icinde|icerisinde))|\b(?:in|within|inside) turkey\b", text)
    if inside_turkey:
        found["TR"] = inside_turkey.start()
    raw["countries"] = sorted(found, key=found.get)  # in the order the traveller named them
    return raw


# ---------- Reading a sentence with the model ----------

def parse_prompt(regions):
    countries = ", ".join("%s=%s" % (code, name) for code, name in sorted(_country_names(regions).items()))
    return (
        "You turn a traveller's request into search choices for EuropeTravel, an app that scores "
        "the regions of Europe. Answer with ONE JSON object and nothing else.\n"
        "Keys (leave out anything the traveller did not ask for; never invent preferences):\n"
        '- "filters": an object. Allowed keys: temperature, rainfall, coast, nature, historic, crowd. '
        'Allowed values: "low", "medium", "high".\n'
        "  temperature: low=cool, medium=mild, high=hot. rainfall: low=dry, high=rainy. "
        "coast: low=inland, high=by the sea. nature: low=built-up or city, high=mountains and wild nature. "
        "historic: high=rich in history and culture. crowd: low=quiet, high=busy.\n"
        '- "month": a number 1-12. For a season use its middle month: summer 7, winter 1, spring 4, autumn 10.\n'
        '- "origin": one of istanbul, ankara, izmir. Only when the traveller starts from one of them.\n'
        '- "max_km": a number from 250 to 5000. Only together with an origin.\n'
        '- "countries": a list of country codes from: ' + countries + ".\n"
        '- "outside_europe": the name of the place, ONLY when the traveller asks for somewhere outside Europe '
        '(for example Central Asia, Japan, Dubai). Still fill in the other keys from the rest of the request. '
        "The app covers Europe, including Turkey and Cyprus. Leave this key out otherwise.\n"
        "The request may be in any language, often Turkish. "
        'Example: "sakin, deniz kenarında, mayısta, İstanbul\'dan 2000 km içinde, İtalya veya Yunanistan" -> '
        '{"filters":{"crowd":"low","coast":"high"},"month":5,"origin":"istanbul","max_km":2000,"countries":["IT","EL"]}'
    )


def outside_notice(place):
    """A sentence telling the visitor the place they asked for is not on the map."""
    if not isinstance(place, str) or not place.strip():
        return None
    place = re.sub(r"[^\w\s'.-]", "", place.strip())[:40]
    return ('EuropeTravel only covers Europe, so "%s" is not on the map. '
            "These results use the rest of what you asked for.") % place


def parse_sentence(text, regions, use_llm=True):
    """Turn a sentence into choices. Returns a dict for the page.

    {"source": "ai" or "rules", "choices": {...}, "understood": [phrases],
     "warning": optional text when the AI could not be used}
    """
    text = (text or "").strip()[:MAX_TEXT_LENGTH]
    warning = None
    raw = None
    source = "rules"

    if use_llm and llm_configured():
        try:
            raw = chat_json(parse_prompt(regions), text)
            source = "ai"
        except AIError as error:
            warning = "The AI could not be used (%s). Used simple keyword matching instead." % error
    elif use_llm:
        warning = "No AI key is set, so simple keyword matching was used."
    else:
        warning = "The AI service is not running, so simple keyword matching was used."

    if raw is None:
        raw = parse_with_rules(text, regions)
    choices = sanitize_choices(raw, regions)

    # If the model returned nothing useful, give the rules a chance too.
    if source == "ai" and is_empty(choices):
        choices = sanitize_choices(parse_with_rules(text, regions), regions)
        source = "rules" if not is_empty(choices) else "ai"

    result = {"source": source, "choices": choices, "understood": describe_choices(choices, regions)}
    notice = outside_notice(raw.get("outside_europe") if isinstance(raw, dict) else None)
    if notice:
        result["notice"] = notice
    if warning:
        result["warning"] = warning
    return result


# ---------- Explaining a region ----------

def build_facts(region, cities, filters, month, threshold=matcher.DEFAULT_THRESHOLD, origin=None):
    """Collect the true facts the explanation may use. Only these reach the model."""
    filters, month = matcher.validate(filters, month)
    facts = {
        "region": region["name"],
        "country": region["country_name"],
        "summary": region.get("summary") or matcher.describe(region),
        "highlights": list(region.get("highlights") or [])[:5],
        "cities": [city["name"] for city in sorted(cities, key=lambda c: -c.get("population", 0))[:4]],
        "wanted": {
            matcher.FILTERS[name]["label"]: matcher.FILTERS[name]["levels"][level] for name, level in filters.items()
        },
        "month": matcher.MONTH_NAMES[month - 1] if month else None,
        "estimated_data": any(
            source in ("curated-estimate", "proxy") for source in (region.get("sources") or {}).values()
        ),
    }

    facts["region_is"] = {}
    for name, spec in matcher.FILTERS.items():
        level = matcher.level_of(matcher.feature_value(region, name, month))
        if level:
            facts["region_is"][spec["label"]] = spec["levels"][level]

    climate = region.get("climate")
    if climate:
        months = (month,) if month else matcher.SUMMER_MONTHS
        facts["climate_for"] = matcher.MONTH_NAMES[month - 1] if month else "June to August"
        facts["daily_high_c"] = round(sum(climate["temp_max_c"][m - 1] for m in months) / len(months))
        facts["rain_mm"] = round(sum(climate["precip_mm"][m - 1] for m in months) / len(months))

    if filters:
        result = matcher.score_region(region, filters, month)
        facts["fit_percent"] = result["score"]
        facts["fit_by_choice"] = {
            matcher.FILTERS[name]["label"]: percent for name, percent in result["matches"].items()
        }
        by_month = matcher.score_by_month(region, filters) if matcher.is_seasonal(filters) else None
        if by_month:
            best = [matcher.MONTH_NAMES[i] for i, score in enumerate(by_month) if score is not None and score >= threshold]
            facts["months_that_fit"] = best
    if origin:
        facts["distance_km"] = matcher.region_distance(region, origin)
        facts["from"] = matcher.ORIGINS[origin]["label"]
    return facts


EXPLAIN_SYSTEM = (
    "You are the friendly travel assistant inside EuropeTravel. Explain to the traveller why this region "
    "does or does not fit what they asked for. Use ONLY the facts in the JSON the user sends: never invent "
    "places, prices, distances or numbers. Write 3 to 4 short sentences of plain text, no lists, no markdown. "
    "Say honestly what fits less well when a choice scores below 100. If estimated_data is true, add that some "
    "of the figures are estimates. Write in {language}."
)


def explain_fallback(facts, lang="en"):
    """A plain explanation from a template, for when the model is not available."""
    name, country = facts["region"], facts["country"]
    fit = facts.get("fit_percent")
    if lang == "tr":
        parts = []
        if fit is not None:
            parts.append("%s (%s) seçimlerinize %%%d uyuyor." % (name, country, fit))
        else:
            parts.append("%s (%s) hakkında kısa bilgi:" % (name, country))
        if facts.get("months_that_fit"):
            parts.append("En uygun aylar: " + ", ".join(facts["months_that_fit"]) + ".")
        if "daily_high_c" in facts:
            parts.append("%s döneminde gündüz sıcaklığı yaklaşık %d °C, yağış ayda yaklaşık %d mm." % (
                facts["climate_for"], facts["daily_high_c"], facts["rain_mm"]))
        parts.append(facts["summary"])
        return " ".join(parts)
    parts = []
    if fit is not None:
        parts.append("%s (%s) fits your choices at %d%%." % (name, country, fit))
    else:
        parts.append("A short look at %s (%s)." % (name, country))
    weak = [label for label, percent in (facts.get("fit_by_choice") or {}).items() if percent < 100]
    if weak:
        parts.append("It fits less well on: " + ", ".join(weak) + ".")
    if facts.get("months_that_fit"):
        parts.append("Best months: " + ", ".join(facts["months_that_fit"]) + ".")
    if "daily_high_c" in facts:
        parts.append("In %s the daily high is about %d C with about %d mm of rain." % (
            facts["climate_for"], facts["daily_high_c"], facts["rain_mm"]))
    parts.append(facts["summary"])
    return " ".join(parts)


def explain_region(facts, lang="en", use_llm=True):
    """Return {"source": "ai" or "rules", "text": ..., "warning": optional}."""
    lang = "tr" if lang == "tr" else "en"
    warning = None
    if use_llm and llm_configured():
        try:
            language = "Turkish" if lang == "tr" else "English"
            text = chat_text(EXPLAIN_SYSTEM.format(language=language), json.dumps(facts, ensure_ascii=False))
            if text:
                return {"source": "ai", "text": text}
            warning = "The AI answered with nothing. Showed a plain summary instead."
        except AIError as error:
            warning = "The AI could not be used (%s). Showed a plain summary instead." % error
    elif use_llm:
        warning = "No AI key is set. Showed a plain summary instead."
    else:
        warning = "The AI service is not running. Showed a plain summary instead."
    return {"source": "rules", "text": explain_fallback(facts, lang), "warning": warning}
