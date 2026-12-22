"""The Flask side of the AI assistant: two routes the page calls.

    POST /api/ai/parse    {"text": "warm and quiet by the sea in May"}
    POST /api/ai/explain  {"region_id": "ES61", "filters": {...}, "month": 7}

Each one forwards the work to the FastAPI service (ai_service/main.py). If that
service is not running, the answer is worked out here with the keyword rules,
so the page never ends up with nothing.
"""
import os

import requests
from flask import Blueprint, jsonify, request

import ai_chat
import ai_core
import matcher

SERVICE_TIMEOUT_S = 35  # a little longer than the model's own timeout


def service_url():
    return os.environ.get("AI_SERVICE_URL", "http://127.0.0.1:8000").rstrip("/")


def call_service(path, payload):
    """POST to the FastAPI service. Returns its JSON, or None if it can't be used."""
    try:
        response = requests.post(service_url() + path, json=payload, timeout=SERVICE_TIMEOUT_S)
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def create_ai_blueprint(store):
    bp = Blueprint("ai", __name__)

    @bp.post("/api/ai/parse")
    def parse():
        body = request.get_json(silent=True)
        text = body.get("text") if isinstance(body, dict) else None
        if not isinstance(text, str) or not text.strip():
            return jsonify({"error": "Send a JSON object with a 'text' sentence."}), 400
        text = text.strip()[: ai_core.MAX_TEXT_LENGTH]

        answer = call_service("/parse", {"text": text})
        if answer is None:
            answer = ai_core.parse_sentence(text, store.regions, use_llm=False)
        # Whatever came back, check it again before it reaches the page.
        choices = ai_core.sanitize_choices(answer.get("choices"), store.regions)
        result = {
            "source": "ai" if answer.get("source") == "ai" else "rules",
            "choices": choices,
            "understood": ai_core.describe_choices(choices, store.regions),
        }
        if answer.get("warning"):
            result["warning"] = str(answer["warning"])
        if answer.get("notice"):
            result["notice"] = str(answer["notice"])[:300]
        return jsonify(result)

    @bp.post("/api/ai/explain")
    def explain():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"error": "Send a JSON object with a 'region_id'."}), 400
        region = store.regions_by_id.get(body.get("region_id"))
        if region is None:
            return jsonify({"error": "Unknown region."}), 404
        try:
            filters, month = matcher.validate(body.get("filters", {}), body.get("month"))
            origin, _ = matcher.validate_distance(body.get("origin"), body.get("max_km"))
        except matcher.FilterError as error:
            return jsonify({"error": str(error)}), 400
        threshold = body.get("threshold")
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            threshold = matcher.DEFAULT_THRESHOLD
        lang = "tr" if body.get("lang") == "tr" else "en"

        facts = ai_core.build_facts(
            region, store.cities_in(region["id"]), filters, month, threshold=threshold, origin=origin
        )
        answer = call_service("/explain", {"facts": facts, "lang": lang})
        if answer is None or not isinstance(answer.get("text"), str):
            answer = ai_core.explain_region(facts, lang, use_llm=False)
        result = {"source": "ai" if answer.get("source") == "ai" else "rules", "text": answer["text"]}
        if answer.get("warning"):
            result["warning"] = str(answer["warning"])
        return jsonify(result)

    @bp.post("/api/ai/chat")
    def chat():
        body = request.get_json(silent=True)
        messages = ai_chat.clean_messages(body.get("messages") if isinstance(body, dict) else None)
        if not messages or messages[-1]["role"] != "user":
            return jsonify({"error": "Send 'messages', a list ending with the traveller's message."}), 400
        choices = ai_core.sanitize_choices(body.get("choices"), store.regions)
        asked = [topic[:20] for topic in body.get("asked", []) if isinstance(topic, str)][:12] if isinstance(body.get("asked"), list) else []
        days = ai_chat.clean_days(body.get("days"))

        answer = call_service("/chat", {"messages": messages, "choices": choices, "asked": asked, "days": days})
        if answer is None or not isinstance(answer.get("reply"), str):
            answer = ai_chat.chat_turn(messages, choices, asked, days, store.regions, use_llm=False)

        # Check again whatever came back, then add what only this server knows.
        new_choices = ai_core.sanitize_choices(answer.get("choices"), store.regions)
        result = {
            "source": "ai" if answer.get("source") == "ai" else "rules",
            "reply": answer["reply"].strip()[: ai_chat.MAX_REPLY_CHARS],
            "choices": new_choices,
            "understood": ai_core.describe_choices(new_choices, store.regions),
            "days": ai_chat.clean_days(answer.get("days")),
            "suggestions": [str(item)[:60] for item in answer.get("suggestions", [])[:4]] if isinstance(answer.get("suggestions"), list) else [],
            "topic": answer.get("topic") if answer.get("topic") in ai_chat.TOPICS_BY_ID else None,
            "ready": answer.get("ready") is True,
            "wants_plan": answer.get("wants_plan") is True,
            "candidates": top_candidates(store, new_choices),
            "region_id": ai_chat.find_mention(messages[-1]["content"], store),
        }
        if answer.get("notice"):
            result["notice"] = str(answer["notice"])[:300]
        if answer.get("warning"):
            result["warning"] = str(answer["warning"])
        return jsonify(result)

    @bp.post("/api/ai/plan")
    def plan():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"error": "Send a JSON object with a 'region_id'."}), 400
        region = store.regions_by_id.get(body.get("region_id"))
        if region is None:
            return jsonify({"error": "Unknown region."}), 404
        choices = ai_core.sanitize_choices(body.get("choices"), store.regions)
        days = ai_chat.clean_days(body.get("days")) or ai_chat.DEFAULT_DAYS
        lang = "tr" if body.get("lang") == "tr" else "en"

        facts = ai_chat.plan_facts(
            region, store.cities_in(region["id"]), choices, days, places_in=store.places_in
        )
        answer = call_service("/plan", {"facts": facts, "days": days, "lang": lang})
        if answer is None or not isinstance(answer.get("plan"), dict):
            answer = ai_chat.plan_region(facts, days, lang, use_llm=False)
        try:
            checked = ai_chat.sanitize_plan(answer["plan"], days)
        except ai_core.AIError:
            answer = ai_chat.plan_region(facts, days, lang, use_llm=False)
            checked = answer["plan"]
        result = {
            "source": "ai" if answer.get("source") == "ai" else "rules",
            "region": {"id": region["id"], "name": region["name"], "country": region["country_name"]},
            "days": days,
            "plan": checked,
        }
        if answer.get("warning"):
            result["warning"] = str(answer["warning"])
        return jsonify(result)

    return bp


def top_candidates(store, choices, count=3):
    """The best regions for these choices, from the app's own matcher."""
    if ai_core.is_empty(choices) or not (choices["filters"] or choices["origin"] or choices["countries"]):
        return []
    try:
        results = matcher.score_all(
            store.regions, choices["filters"], choices["month"],
            origin=choices["origin"], max_km=choices["maxKm"], countries=choices["countries"],
        )
    except matcher.FilterError:
        return []
    inside = [item for item in results if item["score"] is not None and not item["outside"]]
    fitting = [item for item in inside if item["score"] >= matcher.DEFAULT_THRESHOLD]
    chosen = (fitting or inside)[:count]
    return [
        {"id": item["id"], "name": store.regions_by_id[item["id"]]["name"],
         "country": store.regions_by_id[item["id"]]["country_name"], "score": item["score"]}
        for item in chosen
    ]
