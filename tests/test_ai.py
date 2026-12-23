"""Tests for the AI assistant. They never use the network or a real API key."""
import json
import json as json_module

import pytest

import ai_core
import ai_routes
from app import create_app
from store import Store


@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    """Every test starts with no AI key; tests that need one set it."""
    monkeypatch.delenv("AI_API_KEY", raising=False)


@pytest.fixture
def client(store):
    app = create_app(store)
    app.config.update(TESTING=True)
    return app.test_client()


class FakeResponse:
    def __init__(self, content, status=200):
        self.status_code = status
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


# ---------- Keyword rules ----------

def rules(store, sentence):
    return ai_core.sanitize_choices(ai_core.parse_with_rules(sentence, store.regions), store.regions)


def test_fold_makes_turkish_letters_plain():
    assert ai_core.fold("İstanbul'dan ŞIK Çağrı Öğün Ürün Mayıs") == "istanbul'dan sik cagri ogun urun mayis"


@pytest.mark.parametrize(
    "sentence, filters, month",
    [
        ("Warm and quiet by the sea in May", {"temperature": "high", "crowd": "low", "coast": "high"}, 5),
        ("Cool mountains with hiking in July", {"temperature": "low", "nature": "high"}, 7),
        ("Somewhere dry and historic in October", {"rainfall": "low", "historic": "high"}, 10),
        ("Sıcak, sakin, deniz kenarında bir yer, Mayıs'ta", {"temperature": "high", "crowd": "low", "coast": "high"}, 5),
        ("Haziranda tarihi ve kültürel bir tatil", {"historic": "high"}, 6),
        ("Kışın karlı dağlar", {"temperature": "low", "nature": "high"}, 1),
        ("A busy lively city break in spring", {"crowd": "high", "nature": "low"}, 4),
        ("Kalabalık olmayan bir yer, yazın", {"crowd": "low"}, 7),
    ],
)
def test_rules_read_filters_and_month(store, sentence, filters, month):
    choices = rules(store, sentence)
    assert choices["filters"] == filters
    assert choices["month"] == month


def test_may_the_verb_is_not_a_month(store):
    assert rules(store, "We may go somewhere warm")["month"] is None


def test_rules_read_distance_and_origin(store):
    choices = rules(store, "Quiet beach within 1.500 km of Izmir")
    assert choices["origin"] == "izmir"
    assert choices["maxKm"] == 1500


def test_distance_without_origin_starts_from_istanbul(store):
    choices = rules(store, "a beach less than 900 km away")
    assert choices["origin"] == "istanbul"
    assert choices["maxKm"] == 1000  # rounded to the slider step of 250


def test_rules_read_countries_in_english_and_turkish(store):
    assert rules(store, "Italy or Greece")["countries"] == ["IT", "EL"]
    assert rules(store, "İtalya ve Yunanistan'da deniz")["countries"] == ["IT", "EL"]
    assert rules(store, "somewhere in the UK")["countries"] == ["UK"]


def test_from_turkey_does_not_limit_to_turkish_regions(store):
    assert rules(store, "a beach, travelling from Turkey")["countries"] == []


@pytest.mark.parametrize("sentence", [
    "mayısta türkiye içerisinde tarihi bir şehir",
    "Türkiye'de sakin bir yer",
    "a quiet place in Turkey",
])
def test_inside_turkey_picks_turkish_regions(store, sentence):
    assert rules(store, sentence)["countries"] == ["TR"]


@pytest.mark.parametrize("sentence, level", [
    ("mayısta çok sıcak olmayacak tarihi bir şehir", "medium"),
    ("not too hot, with history", "medium"),
    ("very hot beach", "high"),
    ("çok sıcak bir yer", "high"),
])
def test_not_hot_is_not_hot(store, sentence, level):
    assert rules(store, sentence)["filters"]["temperature"] == level


def test_a_sentence_without_wishes_gives_empty_choices(store):
    assert ai_core.is_empty(rules(store, "hello there"))


# ---------- Checking model answers ----------

def test_sanitize_drops_everything_invalid(store):
    raw = {
        "filters": {"temperature": "HIGH", "mood": "high", "coast": "extreme", "crowd": None},
        "month": 13,
        "origin": "paris",
        "max_km": "lots",
        "countries": ["it", "XX", 5, "IT"],
    }
    choices = ai_core.sanitize_choices(raw, store.regions)
    assert choices == {"filters": {"temperature": "high"}, "month": None, "origin": None, "maxKm": None, "countries": ["IT"]}


def test_sanitize_accepts_a_month_written_as_text_or_float(store):
    assert ai_core.sanitize_choices({"month": "7"}, store.regions)["month"] == 7
    assert ai_core.sanitize_choices({"month": 5.0}, store.regions)["month"] == 5
    assert ai_core.sanitize_choices({"month": True}, store.regions)["month"] is None


def test_sanitize_keeps_distance_inside_the_slider(store):
    choices = ai_core.sanitize_choices({"origin": "ankara", "max_km": 99999}, store.regions)
    assert choices["maxKm"] == 5000
    choices = ai_core.sanitize_choices({"origin": "ankara", "max_km": 10}, store.regions)
    assert choices["maxKm"] == 250


def test_sanitize_survives_garbage(store):
    for junk in (None, "text", [], 5):
        assert ai_core.is_empty(ai_core.sanitize_choices(junk, store.regions))


def test_sanitised_choices_are_accepted_by_the_matcher(store):
    import matcher

    choices = rules(store, "Quiet sea in May, 1500 km from Istanbul, Italy or Spain")
    results = matcher.score_all(
        store.regions, choices["filters"], choices["month"],
        origin=choices["origin"], max_km=choices["maxKm"], countries=choices["countries"],
    )
    assert results[0]["score"] is not None


def test_parse_json_object_handles_code_fences():
    assert ai_core.parse_json_object('```json\n{"month": 5}\n```') == {"month": 5}
    with pytest.raises(ai_core.AIError):
        ai_core.parse_json_object("no json here")
    with pytest.raises(ai_core.AIError):
        ai_core.parse_json_object("{broken")


# ---------- parse_sentence with and without a model ----------

def test_parse_without_a_key_uses_rules_and_says_so(store):
    result = ai_core.parse_sentence("warm beach in July", store.regions)
    assert result["source"] == "rules"
    assert "No AI key" in result["warning"]
    assert result["choices"]["filters"] == {"temperature": "high", "coast": "high"}
    assert "July" in result["understood"]


def test_parse_with_a_model(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    answer = {"filters": {"crowd": "low", "coast": "high"}, "month": 5, "origin": "istanbul", "max_km": 2000, "countries": ["IT", "EL"]}
    sent = {}

    def fake_post(url, headers, json, timeout):  # "json" is the request body here
        sent.update(url=url, headers=headers, body=json)
        return FakeResponse(json_module.dumps(answer))

    monkeypatch.setattr(ai_core.requests, "post", fake_post)
    result = ai_core.parse_sentence("sakin, deniz kenarında, mayısta", store.regions)
    assert result["source"] == "ai"
    assert "warning" not in result
    assert result["choices"]["countries"] == ["IT", "EL"]
    assert sent["headers"]["Authorization"] == "Bearer test-key"
    assert sent["url"].endswith("/chat/completions")
    assert sent["body"]["messages"][1]["content"] == "sakin, deniz kenarında, mayısta"


@pytest.mark.parametrize(
    "model, effort, expected",
    [
        ("gemini-3.8-flash", "", {"reasoning_effort": "low"}),
        ("gemini-3.8-flash", "medium", {"reasoning_effort": "medium"}),
        ("llama-3.3-70b-versatile", "", {"temperature": 0}),
    ],
)
def test_gemini_3_is_asked_to_think_briefly(monkeypatch, model, effort, expected):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_MODEL", model)
    monkeypatch.setenv("AI_REASONING_EFFORT", effort)
    sent = {}
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: sent.update(k["json"]) or FakeResponse("{}"))
    ai_core.chat_json("system", "user")
    assert {key: sent[key] for key in ("reasoning_effort", "temperature") if key in sent} == expected


def test_retries_stop_at_the_total_time_limit(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core, "TOTAL_TIMEOUT_S", 0)
    calls = []
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: calls.append(1) or FakeResponse("", status=503))
    assert ai_core.parse_sentence("in May", store.regions)["source"] == "rules"
    assert len(calls) == 1


def test_busy_provider_is_retried(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core, "RETRY_WAIT_S", 0)
    answers = [FakeResponse("", status=503), FakeResponse("", status=429), FakeResponse(json.dumps({"month": 5}))]
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: answers.pop(0))
    result = ai_core.parse_sentence("in May", store.regions)
    assert result["source"] == "ai" and result["choices"]["month"] == 5 and answers == []


def test_a_provider_that_stays_busy_falls_back_to_rules(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core, "RETRY_WAIT_S", 0)
    calls = []
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: calls.append(1) or FakeResponse("", status=503))
    result = ai_core.parse_sentence("quiet beach in May", store.regions)
    assert len(calls) == ai_core.RETRIES + 1
    assert result["source"] == "rules" and "503" in result["warning"]


def test_parse_falls_back_when_the_model_fails(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: FakeResponse("sorry, no", status=500))
    result = ai_core.parse_sentence("warm beach in July", store.regions)
    assert result["source"] == "rules"
    assert "keyword matching" in result["warning"]
    assert result["choices"]["month"] == 7


def test_parse_falls_back_when_the_model_returns_nonsense(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: FakeResponse("this is not json"))
    result = ai_core.parse_sentence("quiet beach", store.regions)
    assert result["source"] == "rules"
    assert result["choices"]["filters"] == {"crowd": "low", "coast": "high"}


def test_the_key_never_leaves_the_server(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "secret-key-123")
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: FakeResponse(json.dumps({"month": 5})))
    result = ai_core.parse_sentence("in May", store.regions)
    assert "secret-key-123" not in json.dumps(result)


# ---------- Explaining a region ----------

def test_build_facts_only_holds_real_data(store):
    region = store.regions_by_id["ES61"]
    facts = ai_core.build_facts(region, store.cities_in("ES61"), {"coast": "high", "temperature": "high"}, 7, origin="istanbul")
    assert facts["region"] == "Andalusia"
    assert facts["country"] == "Spain"
    assert facts["month"] == "July"
    assert facts["daily_high_c"] == 36
    assert 0 <= facts["fit_percent"] <= 100
    assert facts["distance_km"] > 1000
    assert facts["from"] == "Istanbul"


def test_build_facts_without_filters_has_no_fit(store):
    facts = ai_core.build_facts(store.regions_by_id["ES61"], [], {}, None)
    assert "fit_percent" not in facts
    assert facts["climate_for"] == "June to August"


def test_explain_without_a_key_gives_a_plain_summary(store):
    facts = ai_core.build_facts(store.regions_by_id["ES61"], [], {"coast": "high"}, 7)
    result = ai_core.explain_region(facts)
    assert result["source"] == "rules"
    assert "Andalusia" in result["text"]
    assert "warning" in result


def test_explain_in_turkish(store):
    facts = ai_core.build_facts(store.regions_by_id["ES61"], [], {"coast": "high"}, 7)
    assert "uyuyor" in ai_core.explain_region(facts, "tr")["text"]


def test_explain_with_a_model(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: FakeResponse("  Andalusia is hot and by the sea.  "))
    facts = ai_core.build_facts(store.regions_by_id["ES61"], [], {"coast": "high"}, 7)
    assert ai_core.explain_region(facts) == {"source": "ai", "text": "Andalusia is hot and by the sea."}


# ---------- The FastAPI service ----------

def test_fastapi_service():
    from fastapi.testclient import TestClient

    from ai_service.main import app

    service = TestClient(app)
    health = service.get("/health").json()
    assert health["status"] == "ok"
    assert health["llm_configured"] is False

    parsed = service.post("/parse", json={"text": "quiet beach in May"}).json()
    assert parsed["choices"]["month"] == 5
    assert parsed["source"] == "rules"

    assert service.post("/parse", json={"text": ""}).status_code == 422
    assert service.post("/parse", json={"text": "x" * 501}).status_code == 422

    facts = {"region": "Andalusia", "country": "Spain", "summary": "Hot."}
    explained = service.post("/explain", json={"facts": facts, "lang": "en"}).json()
    assert "Andalusia" in explained["text"]
    assert service.post("/explain", json={"facts": facts, "lang": "xx"}).status_code == 422


# ---------- The Flask routes ----------

@pytest.fixture
def service_down(monkeypatch):
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: None)


def test_parse_route_falls_back_when_the_service_is_down(client, service_down):
    body = client.post("/api/ai/parse", json={"text": "warm beach in July"}).get_json()
    assert body["source"] == "rules"
    assert body["choices"]["month"] == 7
    assert body["understood"]
    assert "warning" in body


def test_parse_route_uses_the_service_answer(client, monkeypatch):
    answer = {"source": "ai", "choices": {"filters": {"coast": "high"}, "month": 8, "origin": None, "maxKm": None, "countries": []}}
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: answer)
    body = client.post("/api/ai/parse", json={"text": "beach"}).get_json()
    assert body["source"] == "ai"
    assert body["choices"]["month"] == 8
    assert body["understood"] == ["Seaside (sea and coast)", "August"]


def test_parse_route_checks_what_the_service_sends(client, monkeypatch):
    answer = {"source": "ai", "choices": {"filters": {"coast": "huge", "evil": "high"}, "month": 99, "countries": ["ZZ"]}}
    monkeypatch.setattr(ai_routes, "call_service", lambda path, payload: answer)
    body = client.post("/api/ai/parse", json={"text": "beach"}).get_json()
    assert body["choices"] == {"filters": {}, "month": None, "origin": None, "maxKm": None, "countries": []}
    assert body["understood"] == []


@pytest.mark.parametrize("payload", [None, {}, {"text": ""}, {"text": "   "}, {"text": 5}, [1]])
def test_parse_route_rejects_bad_requests(client, payload):
    assert client.post("/api/ai/parse", json=payload).status_code == 400


def test_explain_route(client, service_down):
    body = client.post("/api/ai/explain", json={
        "region_id": "ES61", "filters": {"coast": "high"}, "month": 7, "origin": "istanbul", "max_km": 3000, "threshold": 70,
    }).get_json()
    assert body["source"] == "rules"
    assert "Andalusia" in body["text"]


def test_explain_route_sends_only_server_side_facts(client, monkeypatch):
    seen = {}

    def fake(path, payload):
        seen.update(path=path, payload=payload)
        return {"source": "ai", "text": "Fine."}

    monkeypatch.setattr(ai_routes, "call_service", fake)
    body = client.post("/api/ai/explain", json={"region_id": "ES61", "filters": {"coast": "high"}, "month": 7, "lang": "tr", "facts": {"region": "HACKED"}}).get_json()
    assert body == {"source": "ai", "text": "Fine."}
    assert seen["path"] == "/explain"
    assert seen["payload"]["lang"] == "tr"
    assert seen["payload"]["facts"]["region"] == "Andalusia"


def test_explain_route_rejects_bad_requests(client, service_down):
    assert client.post("/api/ai/explain", json={"region_id": "NOPE"}).status_code == 404
    assert client.post("/api/ai/explain", json="x").status_code == 400
    assert client.post("/api/ai/explain", json={"region_id": "ES61", "filters": {"coast": "huge"}}).status_code == 400
    assert client.post("/api/ai/explain", json={"region_id": "ES61", "month": 13}).status_code == 400


def test_page_loads_the_assistant(client):
    page = client.get("/").data
    assert b'id="ai-form"' in page
    assert b"js/ai.js" in page
    assert b"css/ai.css" in page


# ---------- Places outside Europe ----------

@pytest.mark.parametrize("sentence", [
    "Orta asyada bulunan soğuk ve kurak bir yer",
    "somewhere cold and dry in Central Asia",
    "Japonya'da sakin bir yer",
])
def test_rules_notice_a_place_outside_europe(store, sentence):
    result = ai_core.parse_sentence(sentence, store.regions, use_llm=False)
    assert "only covers Europe" in result["notice"]


def test_no_notice_for_european_requests(store):
    assert "notice" not in ai_core.parse_sentence("Warm beach in Italy in May", store.regions, use_llm=False)


def test_the_model_can_flag_a_place_outside_europe(store, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "test-key")
    answer = {"filters": {"temperature": "low", "rainfall": "low"}, "outside_europe": "Central Asia"}
    monkeypatch.setattr(ai_core.requests, "post", lambda *a, **k: FakeResponse(json_module.dumps(answer)))
    result = ai_core.parse_sentence("Orta Asya, soğuk ve kurak", store.regions)
    assert result["source"] == "ai"
    assert result["choices"]["filters"] == {"temperature": "low", "rainfall": "low"}
    assert '"Central Asia"' in result["notice"]


def test_notice_text_is_cleaned():
    assert "<" not in ai_core.outside_notice("<script>alert(1)</script>")
    assert ai_core.outside_notice("") is None and ai_core.outside_notice(5) is None


def test_parse_route_passes_the_notice_on(client, service_down):
    body = client.post("/api/ai/parse", json={"text": "cold and dry in Central Asia"}).get_json()
    assert "Central Asia".lower() in body["notice"].lower()
    assert body["choices"]["filters"] == {"temperature": "low", "rainfall": "low"}
