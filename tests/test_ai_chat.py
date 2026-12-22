"""Tests for the conversation and the route plan. No network, no real API key."""
import json

import pytest

import ai_chat
import ai_core
import ai_routes
from app import create_app
from store import Store

EMPTY = {"filters": {}, "month": None, "origin": None, "maxKm": None, "countries": []}


@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("AI_API_KEY", raising=False)


@pytest.fixture
def client(store):
    app = create_app(store)
    app.config.update(TESTING=True)
    return app.test_client()


@pytest.fixture
def service_down(monkeypatch):
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: None)


class FakeResponse:
    def __init__(self, content, status=200):
        self.status_code = status
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


def user(text):
    return {"role": "user", "content": text}


def assistant(text):
    return {"role": "assistant", "content": text}


def fallback(store, messages, choices=EMPTY, asked=(), days=None):
    return ai_chat.chat_fallback(messages, choices, list(asked), days, store.regions)


# ---------- Small helpers ----------

@pytest.mark.parametrize("text, days", [
    ("3 to 4 days", 4), ("3-4 gün", 4), ("Weekend (2 days)", 2), ("Hafta sonu (2 gün)", 2),
    ("A week", 7), ("Bir hafta", 7), ("5 days please", 5), ("10 days", 7), ("hello", None), ("0 days", None),
])
def test_parse_days(text, days):
    assert ai_chat.parse_days(text) == days


def test_merge_keeps_old_wishes_and_adds_new_ones():
    current = dict(EMPTY, filters={"coast": "high", "temperature": "high"}, month=7)
    new = dict(EMPTY, filters={"temperature": "low"}, countries=["EL"])
    merged = ai_chat.merge_choices(current, new)
    assert merged["filters"] == {"coast": "high", "temperature": "low"}
    assert merged["month"] == 7 and merged["countries"] == ["EL"]
    assert current["filters"]["temperature"] == "high"  # the input is not changed


def test_clean_messages_drops_bad_entries_and_keeps_the_latest():
    raw = [{"role": "system", "content": "x"}, "text", {"role": "user", "content": "  "}, {"role": "user", "content": 5}]
    raw += [{"role": "user", "content": "m%d" % n} for n in range(30)]
    cleaned = ai_chat.clean_messages(raw)
    assert len(cleaned) == ai_chat.MAX_HISTORY and cleaned[-1]["content"] == "m29"
    assert ai_chat.clean_messages(None) == []


def test_language_follows_the_traveller():
    assert ai_chat.conversation_language([user("warm beach")]) == "en"
    assert ai_chat.conversation_language([user("sıcak bir yer")]) == "tr"


# ---------- The scripted question flow ----------

def test_the_flow_starts_with_the_month(store):
    result = fallback(store, [user("hello")])
    assert result["topic"] == "month" and "When" in result["reply"]
    assert result["suggestions"] == ["Spring", "Summer", "Autumn", "Winter"]
    assert not result["ready"]


def test_every_suggestion_is_understood_by_the_rules(store):
    """Tapping a suggestion must change the search (except the "no preference" ones)."""
    skips = {"No preference", "Distance doesn't matter", "Fark etmez", "Mesafe fark etmez"}
    for topic in ai_chat.TOPICS:
        for lang in ("en", "tr"):
            for option in topic[lang]["options"]:
                result = fallback(store, [user(option)])
                changed = result["choices"] != EMPTY or result["days"] is not None
                assert changed == (option not in skips), (topic["id"], lang, option)


def test_a_full_conversation_reaches_the_end(store):
    messages, choices, asked, days = [], EMPTY, [], None
    for answer in ["Summer", "Hot and sunny", "By the sea", "Quiet and peaceful", "From Istanbul, up to 1500 km", "3 to 4 days"]:
        messages.append(user(answer))
        result = fallback(store, messages, choices, asked, days)
        choices, days = result["choices"], result["days"]
        if result["topic"]:
            asked.append(result["topic"])
        messages.append(assistant(result["reply"]))
    assert result["ready"] and result["topic"] is None and "map" in result["reply"]
    assert choices["filters"] == {"temperature": "high", "coast": "high", "crowd": "low"}
    assert choices["month"] == 7 and choices["origin"] == "istanbul" and choices["maxKm"] == 1500 and days == 4


def test_not_knowing_gets_an_explanation_and_the_same_question_again(store):
    first = fallback(store, [user("hi")])
    result = fallback(store, [user("hi"), assistant(first["reply"]), user("I don't know")], asked=["month"])
    assert result["topic"] == "month" and not result["ready"]
    assert "season" in result["reply"] and "Which sounds closest" in result["reply"]
    assert result["suggestions"] == ["Spring", "Summer", "Autumn", "Winter"]


def test_not_knowing_in_turkish(store):
    result = fallback(store, [user("bilmiyorum")], asked=["temperature"])
    assert result["topic"] == "temperature" and "ceket" in result["reply"]


def test_one_answer_can_fill_several_topics(store):
    result = fallback(store, [user("Warm and quiet by the sea in May")])
    assert set(result["choices"]["filters"]) == {"temperature", "crowd", "coast"} and result["choices"]["month"] == 5
    assert result["topic"] == "origin"  # month, weather, setting and crowd are done


def test_asking_for_a_plan_ends_the_questions(store):
    result = fallback(store, [user("plan a route please")])
    assert result["ready"] and result["wants_plan"] and result["topic"] is None


def test_a_topic_is_explained_once_and_then_skipped(store):
    first = fallback(store, [user("hi")])
    messages = [user("hi"), assistant(first["reply"]), user("no idea")]
    explained = fallback(store, messages, asked=["month"])
    assert explained["topic"] == "month" and "Which sounds closest" in explained["reply"]

    messages += [assistant(explained["reply"]), user("still no idea")]
    skipped = fallback(store, messages, asked=["month"])
    assert skipped["topic"] == "temperature" and skipped["reply"].startswith("No problem, we'll skip")


def test_a_topic_is_never_asked_twice(store):
    result = fallback(store, [user("Summer, quiet")], asked=["month", "temperature"])
    assert result["topic"] not in ("month", "temperature", "crowd")


# ---------- chat_turn with the language model ----------

MODEL_ANSWER = {
    "reply": "Got it, cooler then. Do you prefer quiet or lively places?",
    "choices": {"filters": {"temperature": "low", "coast": "high"}, "month": 7},
    "days": 4, "suggestions": ["Quiet", "Lively", "Not sure"], "ready": False, "wants_plan": False,
}


def mock_model(monkeypatch, answer):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    calls = []

    def fake_post(url, headers, json, timeout):  # "json" is the request body
        calls.append(json)
        return FakeResponse(answer if isinstance(answer, str) else json_module.dumps(answer))

    monkeypatch.setattr(ai_core.requests, "post", fake_post)
    return calls


import json as json_module  # noqa: E402  (the fake above needs the module under another name)


def test_chat_turn_with_a_model(store, monkeypatch):
    calls = mock_model(monkeypatch, MODEL_ANSWER)
    current = dict(EMPTY, filters={"temperature": "high", "coast": "high"}, month=7)
    messages = [user("warm sea in July"), assistant("Nice!"), user("make it cooler")]
    result = ai_chat.chat_turn(messages, current, [], None, store.regions)
    assert result["source"] == "ai" and result["reply"].startswith("Got it")
    assert result["choices"]["filters"] == {"temperature": "low", "coast": "high"}
    assert result["days"] == 4 and result["suggestions"] == ["Quiet", "Lively", "Not sure"]
    sent = calls[0]["messages"]
    assert sent[0]["role"] == "system" and '"temperature": "high"' in sent[0]["content"]  # the model sees the current choices
    assert [m["role"] for m in sent[1:]] == ["user", "assistant", "user"]


def test_an_empty_model_answer_does_not_wipe_the_search(store, monkeypatch):
    mock_model(monkeypatch, dict(MODEL_ANSWER, choices={}))
    current = dict(EMPTY, filters={"coast": "high"})
    result = ai_chat.chat_turn([user("hmm")], current, [], None, store.regions)
    assert result["choices"]["filters"] == {"coast": "high"}


def test_model_output_is_checked(store, monkeypatch):
    mock_model(monkeypatch, {
        "reply": "x" * 5000, "choices": {"filters": {"coast": "huge", "mood": "high"}, "month": 40},
        "days": 99, "suggestions": ["ok", 5, "", "b", "c", "d", "e"], "ready": "yes", "wants_plan": 1,
    })
    result = ai_chat.chat_turn([user("hi")], EMPTY, [], None, store.regions)
    assert len(result["reply"]) == ai_chat.MAX_REPLY_CHARS
    assert result["choices"] == ai_core.sanitize_choices({}, store.regions)
    assert result["days"] is None
    assert result["suggestions"] == ["ok", "b", "c", "d"]
    assert result["ready"] is False and result["wants_plan"] is False  # only a real true counts


def test_a_model_that_flags_a_place_outside_europe(store, monkeypatch):
    mock_model(monkeypatch, dict(MODEL_ANSWER, outside_europe="Japan"))
    result = ai_chat.chat_turn([user("Japan please")], EMPTY, [], None, store.regions)
    assert '"Japan"' in result["notice"]


@pytest.mark.parametrize("answer", ["not json at all", {"no": "reply"}, {"reply": "   "}])
def test_chat_falls_back_when_the_model_answer_is_unusable(store, monkeypatch, answer):
    mock_model(monkeypatch, answer)
    result = ai_chat.chat_turn([user("hello")], EMPTY, [], None, store.regions)
    assert result["source"] == "rules" and result["topic"] == "month" and "warning" in result


def test_chat_falls_back_when_the_provider_is_down(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core, "RETRY_WAIT_S", 0)
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: FakeResponse("", status=503))
    result = ai_chat.chat_turn([user("hello")], EMPTY, [], None, store.regions)
    assert result["source"] == "rules" and "503" in result["warning"]


def test_the_last_message_must_come_from_the_traveller(store):
    with pytest.raises(ValueError):
        ai_chat.chat_turn([user("hi"), assistant("hello")], EMPTY, [], None, store.regions)
    with pytest.raises(ValueError):
        ai_chat.chat_turn([], EMPTY, [], None, store.regions)


def test_find_mention(store):
    assert ai_chat.find_mention("please plan Andalusia for me", store) == "ES61"
    assert ai_chat.find_mention("a trip to Seville", store) == "ES61"  # a city leads to its region
    assert ai_chat.find_mention("somewhere warm", store) is None


# ---------- The route plan ----------

@pytest.fixture
def andalusia_facts(store):
    region = store.regions_by_id["ES61"]
    choices = dict(EMPTY, filters={"coast": "high"}, month=7)
    return ai_chat.plan_facts(region, store.cities_in("ES61"), choices, 3, places_in=store.places_in)


def test_plan_facts_hold_real_data_only(andalusia_facts):
    assert andalusia_facts["region"] == "Andalusia" and andalusia_facts["days"] == 3
    seville = andalusia_facts["cities"][0]
    assert seville["name"] == "Seville" and "Royal Alcazar" in [p["name"] for p in seville["places"]]
    assert len(andalusia_facts["cities"]) <= 5 and andalusia_facts["fit_percent"] >= 0


def test_plan_fallback_uses_the_app_data(andalusia_facts):
    plan = ai_chat.plan_fallback(andalusia_facts, 3)
    assert len(plan["days"]) == 3 and plan["days"][0]["title"] == "Day 1: Seville"
    assert plan["days"][0]["stops"][0]["name"] == "Royal Alcazar"
    assert plan["intro"] == andalusia_facts["summary"]


def test_plan_fallback_in_turkish(andalusia_facts):
    assert ai_chat.plan_fallback(andalusia_facts, 2, "tr")["days"][0]["title"].startswith("1. gün")


def test_plan_fallback_for_a_region_without_city_details(store):
    region = next(r for r in store.regions if not store.cities_in(r["id"]))
    facts = ai_chat.plan_facts(region, [], EMPTY, 3)
    plan = ai_chat.plan_fallback(facts, 3)
    assert len(plan["days"]) == 1 and plan["days"][0]["stops"]


def test_plan_with_a_model(andalusia_facts, monkeypatch):
    calls = mock_model(monkeypatch, {
        "title": "Andalusia in 3 days", "intro": "Hot and historic.", "best_time": "Go in May.",
        "days": [{"title": "Seville", "stops": [{"name": "Alcazar", "note": "Palace"}, "Giralda"], "tip": "Book ahead"}] * 5,
        "tips": ["Drink water", "", "Wear a hat", "c", "d"],
    })
    result = ai_chat.plan_region(andalusia_facts, 3)
    assert result["source"] == "ai" and len(result["plan"]["days"]) == 3  # cut to the days asked for
    assert result["plan"]["days"][0]["stops"] == [{"name": "Alcazar", "note": "Palace"}, {"name": "Giralda", "note": ""}]
    assert result["plan"]["tips"] == ["Drink water", "Wear a hat", "c"]
    system = calls[0]["messages"][0]["content"]
    assert "3-day route" in system and "never invent" in system and "English" in system


@pytest.mark.parametrize("answer", ["nope", {"days": []}, {"days": [{"stops": []}]}, {"days": "x"}])
def test_plan_falls_back_when_the_model_answer_is_unusable(andalusia_facts, monkeypatch, answer):
    mock_model(monkeypatch, answer)
    result = ai_chat.plan_region(andalusia_facts, 2)
    assert result["source"] == "rules" and result["plan"]["days"] and "warning" in result


def test_plan_without_a_key(andalusia_facts):
    result = ai_chat.plan_region(andalusia_facts, 2)
    assert result["source"] == "rules" and "No AI key" in result["warning"]


# ---------- FastAPI ----------

def test_fastapi_chat_and_plan(andalusia_facts):
    from fastapi.testclient import TestClient

    from ai_service.main import app

    service = TestClient(app)
    chat = service.post("/chat", json={"messages": [{"role": "user", "content": "hello"}]}).json()
    assert chat["topic"] == "month" and chat["source"] == "rules"
    assert service.post("/chat", json={"messages": []}).status_code == 422
    assert service.post("/chat", json={"messages": [{"role": "assistant", "content": "hi"}]}).status_code == 422
    assert service.post("/chat", json={"messages": [{"role": "boss", "content": "hi"}]}).status_code == 422

    plan = service.post("/plan", json={"facts": andalusia_facts, "days": 2, "lang": "en"}).json()
    assert len(plan["plan"]["days"]) == 2
    assert service.post("/plan", json={"facts": andalusia_facts, "days": 20}).status_code == 422


# ---------- Flask ----------

def chat_body(*texts, **extra):
    return dict({"messages": [user(t) for t in texts]}, **extra)


def test_chat_route_without_the_service(client, service_down):
    body = client.post("/api/ai/chat", json=chat_body("Warm and quiet by the sea in May")).get_json()
    assert body["source"] == "rules" and body["choices"]["month"] == 5
    assert body["candidates"] and set(body["candidates"][0]) == {"id", "name", "country", "score"}
    assert body["topic"] == "origin" and body["suggestions"]


def test_chat_route_finds_a_named_region(client, service_down):
    body = client.post("/api/ai/chat", json=chat_body("plan a route for Andalusia")).get_json()
    assert body["wants_plan"] is True and body["region_id"] == "ES61"


def test_chat_route_has_no_candidates_before_any_wish(client, service_down):
    assert client.post("/api/ai/chat", json=chat_body("hello")).get_json()["candidates"] == []


def test_chat_route_checks_what_the_service_sends(client, monkeypatch):
    answer = {
        "source": "ai", "reply": "Hi " + "x" * 3000, "choices": {"filters": {"coast": "huge"}, "month": 99},
        "days": 50, "suggestions": ["a", "b", "c", "d", "e", "f"], "topic": "<script>", "ready": "yes", "notice": "n" * 999,
    }
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: answer)
    body = client.post("/api/ai/chat", json=chat_body("hi")).get_json()
    assert len(body["reply"]) == ai_chat.MAX_REPLY_CHARS and body["choices"]["filters"] == {} and body["days"] is None
    assert len(body["suggestions"]) == 4 and body["topic"] is None and body["ready"] is False and len(body["notice"]) == 300


def test_chat_route_sends_only_clean_data_to_the_service(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: seen.update(path=path, payload=payload))
    client.post("/api/ai/chat", json=chat_body("hi", choices={"filters": {"coast": "high", "evil": "x"}, "month": 99}, asked=["month", 5], days=3))
    assert seen["path"] == "/chat"
    assert seen["payload"]["choices"]["filters"] == {"coast": "high"} and seen["payload"]["choices"]["month"] is None
    assert seen["payload"]["asked"] == ["month"] and seen["payload"]["days"] == 3


@pytest.mark.parametrize("payload", [None, {}, {"messages": []}, {"messages": "hi"}, {"messages": [assistant("hi")]}, {"messages": [{"role": "user", "content": ""}]}])
def test_chat_route_rejects_bad_requests(client, payload):
    assert client.post("/api/ai/chat", json=payload).status_code == 400


def test_plan_route_without_the_service(client, service_down):
    body = client.post("/api/ai/plan", json={"region_id": "ES61", "choices": {"filters": {"coast": "high"}, "month": 7}, "days": 3}).get_json()
    assert body["source"] == "rules" and body["region"]["name"] == "Andalusia" and len(body["plan"]["days"]) == 3


def test_plan_route_with_a_service_answer(client, monkeypatch):
    plan = {"title": "T", "intro": "I", "best_time": "", "days": [{"title": "d", "stops": [{"name": "s", "note": ""}], "tip": ""}], "tips": []}
    seen = {}
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: seen.update(path=path, payload=payload) or {"source": "ai", "plan": plan})
    body = client.post("/api/ai/plan", json={"region_id": "ES61", "days": 2, "lang": "tr"}).get_json()
    assert body["source"] == "ai" and body["plan"]["title"] == "T"
    assert seen["path"] == "/plan" and seen["payload"]["lang"] == "tr" and seen["payload"]["facts"]["region"] == "Andalusia"


def test_plan_route_replaces_a_bad_service_plan(client, monkeypatch):
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: {"source": "ai", "plan": {"days": [{"stops": []}]}})
    body = client.post("/api/ai/plan", json={"region_id": "ES61", "days": 2}).get_json()
    assert body["source"] == "rules" and body["plan"]["days"]


def test_plan_route_rejects_bad_requests(client, service_down):
    assert client.post("/api/ai/plan", json={"region_id": "NOPE"}).status_code == 404
    assert client.post("/api/ai/plan", json="x").status_code == 400
    body = client.post("/api/ai/plan", json={"region_id": "ES61", "days": 99}).get_json()
    assert body["days"] == ai_chat.DEFAULT_DAYS  # an impossible length becomes the default


def test_page_has_the_chat(client):
    page = client.get("/").data
    assert b'id="ai-thread"' in page and b'id="ai-days"' in page and b'id="ai-form"' in page
