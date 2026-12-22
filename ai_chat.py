"""The AI assistant as a conversation, and the route plan it can write.

Two jobs, built on ai_core.py (no Flask and no FastAPI in this file):

1. chat_turn(): one turn of a chat. The traveller says something ("warm and
   quiet, but I don't know where"), and the assistant updates the search
   choices, answers, and asks ONE useful follow-up question with a few
   tap-to-answer suggestions. If the traveller does not know, it explains the
   question in plain words first. The chat goes on for as many turns as the
   traveller likes: "make it cooler" or "add Greece" simply change the choices.
2. plan_region(): a day-by-day route for one region, with a short text about
   the place.

As everywhere in the AI assistant, the language model only suggests. Search
choices are checked by ai_core.sanitize_choices() and regions come from the
app's own matcher, never from the model. Without an API key (or when the
network fails) a scripted question flow and a template route take over, so the
feature still works.
"""
import json
import re

import ai_core
import matcher
from ai_core import AIError, fold

MAX_HISTORY = 14      # latest chat messages sent to the model
MAX_CHARS = ai_core.MAX_TEXT_LENGTH
MAX_REPLY_CHARS = 900
MAX_DAYS = 7
DEFAULT_DAYS = 3


# ---------- Small helpers ----------

def is_turkish(text):
    return bool(re.search(r"[çğıöşüÇĞİÖŞÜ]", text or "")) or bool(
        re.search(r"\b(bir yer|tatil|sıcak|sicak|sakin|deniz|mayıs|mayis|yaz|kış|kis|merhaba|bilmiyorum|rota)\b", (text or "").lower())
    )


def last_user_text(messages):
    for message in reversed(messages):
        if message["role"] == "user":
            return message["content"]
    return ""


def conversation_language(messages):
    """Turkish if any of the last few things the traveller wrote is Turkish."""
    recent = [m["content"] for m in messages if m["role"] == "user"][-3:]
    return "tr" if any(is_turkish(text) for text in recent) else "en"


def clean_messages(messages):
    """Keep the last MAX_HISTORY valid {"role", "content"} messages."""
    cleaned = []
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict):
            continue
        role, content = message.get("role"), message.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content.strip()[:MAX_CHARS]})
    return cleaned[-MAX_HISTORY:]


def clean_days(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = int(value)
    return value if 1 <= value <= MAX_DAYS else None


def merge_choices(current, new):
    """Put what was just said on top of the choices so far."""
    merged = {
        "filters": dict(current["filters"]),
        "month": current["month"],
        "origin": current["origin"],
        "maxKm": current["maxKm"],
        "countries": list(current["countries"]),
    }
    merged["filters"].update(new["filters"])
    for key in ("month", "origin", "maxKm"):
        if new[key] is not None:
            merged[key] = new[key]
    if new["countries"]:
        merged["countries"] = list(new["countries"])
    return merged


def parse_days(text):
    """How many days the traveller has, from "3-4 days", "a week", "weekend"..."""
    text = fold(text)
    match = re.search(r"(\d+)\s*(?:to|-|ile|ila)\s*(\d+)\s*(?:day|gun)", text)
    if match:
        days = max(int(match.group(1)), int(match.group(2)))
    else:
        match = re.search(r"(\d+)\s*(?:day|gun)", text)
        if match:
            days = int(match.group(1))
        elif re.search(r"weekend|hafta sonu", text):
            days = 2
        elif re.search(r"week|hafta", text):
            days = 7
        else:
            return None
    if days < 1:
        return None
    return min(days, MAX_DAYS)


DONT_KNOW = re.compile(
    r"bilmiyorum|emin degilim|fikrim yok|bilemedim|fark etmez|farketmez|yardim|ne onerirsin|onerin"
    r"|not sure|don'?t know|do not know|no idea|no preference|dunno|help me|you choose|doesn'?t matter|not really"
)
PLAN_WORDS = re.compile(r"\bplan\b|route|itinerary|\brota|program|gezi plani")


# ---------- The scripted question flow (used without AI) ----------

TOPICS = [
    {
        "id": "month",
        "is_set": lambda c, d: c["month"] is not None,
        "en": {
            "question": "When are you thinking of travelling?",
            "explain": "The season changes a lot: summer is hot in the south and pleasant in the north, while winter brings snow to the mountains. A rough season is enough.",
            "options": ["Spring", "Summer", "Autumn", "Winter"],
        },
        "tr": {
            "question": "Ne zaman gitmeyi düşünüyorsunuz?",
            "explain": "Mevsim çok şey değiştirir: yazın güney çok sıcak, kuzey ise rahattır; kışın dağlarda kar olur. Kabaca bir mevsim söylemeniz yeterli.",
            "options": ["İlkbahar", "Yaz", "Sonbahar", "Kış"],
        },
    },
    {
        "id": "temperature",
        "is_set": lambda c, d: "temperature" in c["filters"],
        "en": {
            "question": "What kind of weather do you enjoy on holiday?",
            "explain": "Hot is swim-and-sunbathe weather, mild is comfortable for walking around all day, and cool is jacket weather.",
            "options": ["Hot and sunny", "Mild", "Cool"],
        },
        "tr": {
            "question": "Tatilde nasıl bir hava seversiniz?",
            "explain": "Sıcak, denize girip güneşlenmelik hava; ılık, gün boyu rahatça yürünecek hava; serin ise ceket havasıdır.",
            "options": ["Sıcak ve güneşli", "Ilık", "Serin"],
        },
    },
    {
        "id": "setting",
        "is_set": lambda c, d: any(name in c["filters"] for name in ("coast", "nature", "historic")),
        "en": {
            "question": "Would you rather be by the sea, in the mountains and nature, or in cities full of culture?",
            "explain": "By the sea means beaches and coastal towns. Mountains and nature means hiking, forests and fresh air. Cities and culture means museums, old towns and food. You can mix them.",
            "options": ["By the sea", "Mountains and nature", "Cities and culture"],
        },
        "tr": {
            "question": "Deniz kenarı mı, dağ ve doğa mı, yoksa kültürle dolu şehirler mi?",
            "explain": "Deniz kenarı; plaj ve kıyı kasabaları demektir. Dağ ve doğa; yürüyüş, orman ve temiz hava. Şehir ve kültür ise müzeler, eski mahalleler ve yemek demektir. Karıştırabilirsiniz.",
            "options": ["Deniz kenarı", "Dağ ve doğa", "Şehir ve kültür"],
        },
    },
    {
        "id": "crowd",
        "is_set": lambda c, d: "crowd" in c["filters"],
        "en": {
            "question": "Do you prefer quiet, peaceful places or lively, busy ones?",
            "explain": "Quiet means fewer tourists and calm streets. Lively means busy squares, nightlife and more people around.",
            "options": ["Quiet and peaceful", "Lively and busy", "No preference"],
        },
        "tr": {
            "question": "Sakin ve huzurlu yerler mi, yoksa hareketli ve kalabalık yerler mi?",
            "explain": "Sakin; az turist ve huzurlu sokaklar demektir. Hareketli; kalabalık meydanlar, gece hayatı ve daha çok insan demektir.",
            "options": ["Sakin ve huzurlu", "Hareketli ve kalabalık", "Fark etmez"],
        },
    },
    {
        "id": "origin",
        "is_set": lambda c, d: c["origin"] is not None,
        "en": {
            "question": "Where would you travel from, and how far are you happy to go?",
            "explain": "Distance decides how long you spend getting there. About 1500 km is a short flight, and 3000 km reaches most of Europe.",
            "options": ["From Istanbul, up to 1500 km", "From Istanbul, up to 3000 km", "Distance doesn't matter"],
        },
        "tr": {
            "question": "Nereden yola çıkacaksınız ve en fazla ne kadar uzağa gitmek istersiniz?",
            "explain": "Mesafe, yolda geçireceğiniz süreyi belirler. Yaklaşık 1500 km kısa bir uçuştur, 3000 km ise Avrupa'nın büyük bölümüne yeter.",
            "options": ["İstanbul'dan, en fazla 1500 km", "İstanbul'dan, en fazla 3000 km", "Mesafe fark etmez"],
        },
    },
    {
        "id": "days",
        "is_set": lambda c, d: d is not None,
        "en": {
            "question": "How many days do you have for the trip?",
            "explain": "A weekend fits one or two places. About a week lets you see a whole region at a relaxed pace.",
            "options": ["Weekend (2 days)", "3 to 4 days", "A week"],
        },
        "tr": {
            "question": "Gezi için kaç gününüz var?",
            "explain": "Hafta sonu bir iki yer için yeterlidir. Bir hafta ise bir bölgeyi rahatça gezmenizi sağlar.",
            "options": ["Hafta sonu (2 gün)", "3-4 gün", "Bir hafta"],
        },
    },
]
TOPICS_BY_ID = {topic["id"]: topic for topic in TOPICS}

TEXTS = {
    "en": {
        "got_it": "Got it: {things}.",
        "nothing": "I didn't pick up a preference there, and that's fine.",
        "no_problem": "No problem, I'll ask a few simple questions and explain as we go.",
        "closest": "Which sounds closest?",
        "skip": "No problem, we'll skip that one.",
        "ready": "That's enough to find good matches: the best fits are lit up on the map. Choose a region below and I'll plan a route, or tell me anything you'd like to change.",
        "days": "{n} days",
    },
    "tr": {
        "got_it": "Anladım: {things}.",
        "nothing": "Bunda bir tercih yakalayamadım, sorun değil.",
        "no_problem": "Sorun değil, birkaç basit soru soracağım ve gerekirse açıklayacağım.",
        "closest": "Hangisi size daha yakın?",
        "skip": "Sorun değil, bunu geçelim.",
        "ready": "İyi eşleşmeler bulmak için bu kadarı yeterli: en uygun bölgeler haritada parlıyor. Aşağıdan bir bölge seçin, size bir rota planlayayım ya da değiştirmek istediğiniz bir şey söyleyin.",
        "days": "{n} gün",
    },
}


def chat_fallback(messages, choices, asked, days, regions):
    """One chat turn from keyword rules and the scripted questions."""
    last = last_user_text(messages)
    lang = conversation_language(messages)
    text = TEXTS[lang]
    asked = [topic for topic in asked if topic in TOPICS_BY_ID]

    raw = ai_core.parse_with_rules(last, regions)
    merged = merge_choices(choices, ai_core.sanitize_choices(raw, regions))
    new_days = parse_days(last)
    days = new_days or days

    before = ai_core.describe_choices(choices, regions)
    learned = [phrase for phrase in ai_core.describe_choices(merged, regions) if phrase not in before]
    if new_days:
        learned.append(text["days"].format(n=new_days))

    parts, topic_id, suggestions = [], None, []
    wants_plan = bool(PLAN_WORDS.search(fold(last)))
    unsure = not learned and bool(DONT_KNOW.search(fold(last)))

    if learned:
        parts.append(text["got_it"].format(things=", ".join(learned)))

    previous = next((m["content"] for m in reversed(messages[:-1]) if m["role"] == "assistant"), "")
    explain_it = unsure and bool(asked) and TOPICS_BY_ID[asked[-1]][lang]["explain"] not in previous

    next_topic = None
    if explain_it:
        next_topic = TOPICS_BY_ID[asked[-1]]  # explain the question once, then wait for an answer
        parts.append(next_topic[lang]["explain"] + " " + text["closest"])
    else:
        if unsure and asked:
            parts.append(text["skip"])  # it was explained and they still don't know: move on
        elif unsure:
            parts.append(text["no_problem"])
        elif not learned:
            parts.append(text["nothing"])
        for topic in TOPICS:
            if topic["id"] not in asked and not topic["is_set"](merged, days):
                next_topic = topic
                break
        if next_topic and not wants_plan:
            parts.append(next_topic[lang]["question"])

    ready = wants_plan or next_topic is None
    if ready:
        parts.append(text["ready"])
        topic_id = None
    elif next_topic:
        topic_id = next_topic["id"]
        suggestions = list(next_topic[lang]["options"])

    return {
        "reply": " ".join(parts),
        "choices": merged,
        "days": days,
        "suggestions": suggestions,
        "topic": topic_id,
        "ready": ready,
        "wants_plan": wants_plan,
        "outside_europe": raw.get("outside_europe"),
    }


# ---------- The conversation with the language model ----------

def chat_prompt(regions, choices, days):
    countries = ", ".join("%s=%s" % (code, name) for code, name in sorted(ai_core._country_names(regions).items()))
    current = {
        "filters": choices["filters"], "month": choices["month"], "origin": choices["origin"],
        "max_km": choices["maxKm"], "countries": choices["countries"],
    }
    return (
        "You are a friendly, patient travel advisor inside EuropeTravel, an app that scores regions of Europe "
        "(Turkey and Cyprus included). You help the traveller work out what kind of trip they want, step by step, "
        "and the app shows the matching regions on a map. Answer with ONE JSON object and nothing else.\n\n"
        "Each turn:\n"
        "1. Update the search choices from what the traveller just said. Keep earlier wishes unless they change them "
        "(\"make it cooler\" changes only the temperature; \"forget the sea\" removes coast).\n"
        "2. Write a short reply (1 to 3 sentences) in the traveller's language, often Turkish. Say briefly what you "
        "understood or changed, then ask exactly ONE follow-up question about the most useful thing still unknown. "
        "Usual order: month or season, weather, sea or mountains or cities, quiet or lively, where they travel from "
        "and how far, how many days. Skip anything already known. Be warm and never pushy.\n"
        "3. If the traveller says they don't know, are unsure or ask for help, do NOT repeat the question. Explain it in "
        "plain words with a concrete contrast (for example quiet village versus busy old town) and offer 2 to 4 options.\n"
        "4. Give 2 to 4 short suggestions the traveller can tap as their answer. Each is written as the traveller would say it.\n"
        "5. Do not name or describe specific regions and do not make claims about places: the app shows the matches "
        "and writes the route itself. You only talk about the traveller's wishes.\n"
        "6. After about 4 to 6 answers, or whenever the traveller asks for a plan or route, set ready to true and say "
        "the best matches are on the map and that you can plan a route for one of them.\n\n"
        "JSON keys:\n"
        '- "reply": text.\n'
        '- "choices": the COMPLETE updated choices: {"filters": {...}, "month": 1-12 or null, "origin": '
        '"istanbul"|"ankara"|"izmir" or null, "max_km": 250-5000 or null, "countries": [codes]}.\n'
        "  Filter keys: temperature (low=cool, medium=mild, high=hot), rainfall (low=dry, high=rainy), coast "
        "(low=inland, high=sea), nature (low=built-up, high=mountains and wild), historic (high=rich in history and "
        "culture), crowd (low=quiet, high=busy). Values: low, medium, high. For a season use its middle month "
        "(summer 7, winter 1, spring 4, autumn 10). Country codes: " + countries + ".\n"
        '- "days": trip length 1-7, or null if not said.\n'
        '- "suggestions": list of 2 to 4 short strings.\n'
        '- "ready": true or false.\n'
        '- "wants_plan": true only if the traveller asked for a plan or route.\n'
        '- "outside_europe": the place name, ONLY if they ask for somewhere outside Europe; otherwise leave out.\n\n'
        "Current choices: " + json.dumps(current) + "\nTrip length so far: " + json.dumps(days)
    )


def _from_model(raw, choices, days, regions):
    reply = raw.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise AIError("The AI answer had no reply.")
    new_choices = ai_core.sanitize_choices(raw.get("choices"), regions) if isinstance(raw.get("choices"), dict) else choices
    if ai_core.is_empty(new_choices) and not ai_core.is_empty(choices):
        new_choices = choices  # an empty answer is more likely a slip than "forget everything"
    suggestions = []
    for item in raw.get("suggestions") if isinstance(raw.get("suggestions"), list) else []:
        if isinstance(item, str) and item.strip() and len(suggestions) < 4:
            suggestions.append(item.strip()[:60])
    return {
        "reply": reply.strip()[:MAX_REPLY_CHARS],
        "choices": new_choices,
        "days": clean_days(raw.get("days")) or days,
        "suggestions": suggestions,
        "topic": None,
        "ready": raw.get("ready") is True,
        "wants_plan": raw.get("wants_plan") is True,
        "outside_europe": raw.get("outside_europe"),
    }


def chat_turn(messages, choices, asked, days, regions, use_llm=True):
    """One chat turn. Returns the dict the page needs.

    messages: [{"role": "user"|"assistant", "content": str}], the last one from the traveller.
    choices:  the search choices so far (any dict; it is cleaned here).
    asked:    topics the scripted flow has asked already (only used without AI).
    days:     trip length so far, or None.
    """
    messages = clean_messages(messages)
    if not messages or messages[-1]["role"] != "user":
        raise ValueError("The last message must come from the traveller.")
    choices = ai_core.sanitize_choices(choices, regions)
    days = clean_days(days)
    asked = [topic for topic in (asked if isinstance(asked, list) else []) if isinstance(topic, str)][:12]

    warning = None
    outcome, source = None, "rules"
    if use_llm and ai_core.llm_configured():
        try:
            prompt = [{"role": "system", "content": chat_prompt(regions, choices, days)}] + messages
            outcome = _from_model(ai_core.chat_json_messages(prompt), choices, days, regions)
            source = "ai"
        except AIError as error:
            warning = "The AI could not be used (%s). The simple question flow took over." % error
    elif use_llm:
        warning = "No AI key is set, so the simple question flow was used."
    else:
        warning = "The AI service is not running, so the simple question flow was used."
    if outcome is None:
        outcome = chat_fallback(messages, choices, asked, days, regions)

    clean = ai_core.sanitize_choices(outcome["choices"], regions)
    result = {
        "source": source,
        "reply": outcome["reply"],
        "choices": clean,
        "understood": ai_core.describe_choices(clean, regions),
        "days": outcome["days"],
        "suggestions": outcome["suggestions"],
        "topic": outcome["topic"],
        "ready": bool(outcome["ready"] or outcome["wants_plan"]),
        "wants_plan": bool(outcome["wants_plan"]),
    }
    notice = ai_core.outside_notice(outcome.get("outside_europe"))
    if notice:
        result["notice"] = notice
    if warning:
        result["warning"] = warning
    return result


def find_mention(text, store):
    """The id of a region (or the region of a big city) named in the text, if any."""
    text = fold(text)
    best = None  # (position, region id)

    def look(name, region_id):
        nonlocal best
        name = fold(name)
        if len(name) < 4:
            return
        match = re.search(r"\b" + re.escape(name) + r"\b", text)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), region_id)

    for region in store.regions:
        look(region["name"], region["id"])
    for city in store.cities_by_id.values():
        if city.get("population", 0) >= 200000 and city.get("region_id"):
            look(city["name"], city["region_id"])
    return best[1] if best else None


# ---------- The route plan ----------

def plan_facts(region, cities, choices, days, threshold=matcher.DEFAULT_THRESHOLD, places_in=lambda city_id: []):
    """The true facts the route may use: the region's facts plus its cities and sights."""
    facts = ai_core.build_facts(region, cities, choices["filters"], choices["month"], threshold, origin=choices["origin"])
    detailed = []
    for city in sorted(cities, key=lambda c: -c.get("population", 0))[:5]:
        detailed.append({
            "name": city["name"],
            "population": city.get("population"),
            "summary": (city.get("summary") or "")[:220],
            "things_to_do": list(city.get("things_to_do") or [])[:4],
            "places": [
                {"name": place["name"], "category": place.get("category"), "description": (place.get("description") or "")[:160]}
                for place in places_in(city["id"])[:4]
            ],
        })
    facts["cities"] = detailed
    facts["days"] = days
    return facts


PLAN_SYSTEM = (
    "You are a friendly local travel planner inside EuropeTravel. Write a {days}-day route for the region described "
    "in the JSON the user sends. Rules: base the route on the cities and sights in the facts. You may add other famous "
    "sights of this region that you are certain exist, but never invent businesses, prices, opening hours or "
    "transport times. Keep each day realistic: 2 to 4 stops, in one base city or a short hop between close ones. "
    "Respect the traveller's wishes in 'wanted' and the month. If estimated_data is true, say in the intro that some "
    "figures are estimates. Write in {language}. Answer with ONE JSON object and nothing else:\n"
    '{{"title": short title, "intro": 2 to 3 sentences describing the region and why it fits, '
    '"best_time": one sentence about when to go (use months_that_fit if present), '
    '"days": [{{"title": short, "stops": [{{"name": place, "note": one short sentence}}], "tip": one short practical tip}}], '
    '"tips": up to 3 short practical tips}}'
)


def _text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ""


def sanitize_plan(raw, days):
    """Keep only well-formed text and a sane shape. Raises AIError if nothing usable is left."""
    if not isinstance(raw, dict):
        raise AIError("The plan was not a JSON object.")
    plan_days = []
    for day in raw.get("days") if isinstance(raw.get("days"), list) else []:
        if not isinstance(day, dict):
            continue
        stops = []
        for stop in day.get("stops") if isinstance(day.get("stops"), list) else []:
            if isinstance(stop, dict) and _text(stop.get("name"), 80):
                stops.append({"name": _text(stop.get("name"), 80), "note": _text(stop.get("note"), 240)})
            elif isinstance(stop, str) and stop.strip():
                stops.append({"name": stop.strip()[:80], "note": ""})
        if stops:
            plan_days.append({"title": _text(day.get("title"), 80), "stops": stops[:5], "tip": _text(day.get("tip"), 240)})
    if not plan_days:
        raise AIError("The plan had no days.")
    tips = [_text(tip, 200) for tip in raw["tips"] if _text(tip, 200)][:3] if isinstance(raw.get("tips"), list) else []
    return {
        "title": _text(raw.get("title"), 80),
        "intro": _text(raw.get("intro"), 700),
        "best_time": _text(raw.get("best_time"), 240),
        "days": plan_days[:days],
        "tips": tips,
    }


def plan_fallback(facts, days, lang="en"):
    """A plain route from the app's own data, for when the model is not available."""
    tr = lang == "tr"
    chunks, fillers = [], []  # (city, stops); cities without sights are only used to fill the days
    for city in facts.get("cities") or []:
        # Named sights first. The loose "things to do" often repeat them, so they are only a second choice.
        stops = [{"name": p["name"], "note": p["description"]} for p in city["places"]]
        if not stops:
            stops = [{"name": text, "note": ""} for text in city["things_to_do"]]
        if not stops:
            fillers.append((city["name"], [{"name": ("Keşfedin: " if tr else "Explore ") + city["name"], "note": ("Bölgenin iyi bir üssü." if tr else "A good base in this region.")}]))
            continue
        for start in range(0, len(stops), 3):
            chunks.append((city["name"], stops[start:start + 3]))
    chunks += fillers
    if not chunks and facts.get("highlights"):
        chunks.append((facts["region"], [{"name": text, "note": ""} for text in facts["highlights"][:4]]))
    if not chunks:
        chunks.append((facts["region"], [{"name": ("Bölgeyi keşfedin" if tr else "Explore the region"), "note": facts["summary"]}]))

    plan_days = [
        {"title": ("%d. gün: %s" if tr else "Day %d: %s") % (number + 1, city), "stops": stops, "tip": ""}
        for number, (city, stops) in enumerate(chunks[:days])
    ]
    best = ""
    if facts.get("months_that_fit"):
        best = ("En uygun aylar: " if tr else "Best months: ") + ", ".join(facts["months_that_fit"]) + "."
    elif "daily_high_c" in facts:
        best = (
            "%s döneminde gündüz sıcaklığı yaklaşık %d °C, yağış ayda yaklaşık %d mm." if tr
            else "In %s expect about %d °C by day and about %d mm of rain a month."
        ) % (facts["climate_for"], facts["daily_high_c"], facts["rain_mm"])
    return {
        "title": ("%s için rota" if tr else "A route through %s") % facts["region"],
        "intro": facts["summary"],
        "best_time": best,
        "days": plan_days,
        "tips": [],
    }


def plan_region(facts, days, lang="en", use_llm=True):
    """Return {"source": "ai"|"rules", "plan": {...}, "warning": optional}."""
    lang = "tr" if lang == "tr" else "en"
    days = clean_days(days) or DEFAULT_DAYS
    warning = None
    if use_llm and ai_core.llm_configured():
        try:
            system = PLAN_SYSTEM.format(days=days, language="Turkish" if lang == "tr" else "English")
            raw = ai_core.chat_json_messages(
                [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
                temperature=0.4,
            )
            return {"source": "ai", "plan": sanitize_plan(raw, days)}
        except AIError as error:
            warning = "The AI could not be used (%s). Showed a basic route from the app's data instead." % error
    elif use_llm:
        warning = "No AI key is set. Showed a basic route from the app's data instead."
    else:
        warning = "The AI service is not running. Showed a basic route from the app's data instead."
    return {"source": "rules", "plan": plan_fallback(facts, days, lang), "warning": warning}
