"""API tests (docs/testing/test-plan.md section 2.4). No keys, no network."""

import os
import re

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.sentences import medicine_lines, opening_line

EXAMPLE = "Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din."


PG_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(params=["sqlite"] + (["postgres"] if PG_URL else []))
def client(request, tmp_path):
    url = PG_URL if request.param == "postgres" else ""
    app = create_app(Settings(data_dir=tmp_path, public_base_url="", clinic_name="Test Clinic",
                              database_url=url))
    if url:
        app.state.store.reset_for_tests()
    with TestClient(app) as c:
        yield c


def parsed_items(client, text=EXAMPLE):
    r = client.post("/api/parse", json={"text": text})
    assert r.status_code == 200
    return r.json()["items"]


def card_body(items, **overrides):
    body = {
        "source_text": EXAMPLE, "items": items, "language": "hi", "source": "clinician",
        "private": False, "handoff": "link", "confirmed": True, "edits": 0,
        "seconds_to_confirm": 12,
    }
    body.update(overrides)
    return body


def create(client, **overrides):
    r = client.post("/api/cards", json=card_body(parsed_items(client), **overrides))
    assert r.status_code == 200, r.text
    return r.json()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_main_screen_without_keys(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_config_reports_keyed_features_off(client):
    cfg = client.get("/api/config").json()
    assert cfg["reader_model"] is False and cfg["hosted_tts"] is False
    langs = {lang["code"]: lang for lang in cfg["languages"]}
    assert set(langs) == {"hi", "mr", "en", "bn"}
    assert langs["bn"]["reviewed"] is False


def test_parse_example_gives_two_clean_items(client):
    items = parsed_items(client)
    assert len(items) == 2
    assert all(item["flags"] == [] for item in items)
    assert items[0]["name_matched"] == "Pan" and items[1]["name_matched"] == "Azee"


def test_card_requires_confirmed_true(client):
    r = client.post("/api/cards", json=card_body(parsed_items(client), confirmed=False))
    assert r.status_code in (400, 422)


def test_card_rejects_unresolved_blocking_flag(client):
    items = parsed_items(client, "Pan 40 ek goli subah khali pet.")
    r = client.post("/api/cards", json=card_body(items))
    assert r.status_code == 422


def test_card_accepts_flag_resolved_by_not_said(client):
    items = parsed_items(client, "Pan 40 ek goli subah khali pet.")
    items[0]["not_said"] = ["duration_days"]
    r = client.post("/api/cards", json=card_body(items))
    assert r.status_code == 200, r.text


def test_server_recomputes_flags_ignoring_client_flags(client):
    items = parsed_items(client, "Pan 40 ek goli subah khali pet.")
    items[0]["flags"] = []
    r = client.post("/api/cards", json=card_body(items))
    assert r.status_code == 422


def test_card_rejects_unknown_source_and_language(client):
    items = parsed_items(client)
    assert client.post("/api/cards", json=card_body(items, source="pharma")).status_code == 422
    assert client.post("/api/cards", json=card_body(items, source=None)).status_code == 422
    assert client.post("/api/cards", json=card_body(items, language="xx")).status_code == 422


def test_card_rejects_ambiguous_name(client):
    items = parsed_items(client)
    items[0]["match_status"] = "ambiguous"
    assert client.post("/api/cards", json=card_body(items)).status_code == 422


def test_create_card_returns_id_and_code(client):
    card = create(client)
    assert len(card["id"]) == 22
    assert re.fullmatch(r"\d{6}", card["short_code"])
    assert card["url"].endswith("/c/" + card["id"])


def test_get_card_sentences_come_from_sentences_module(client):
    card = create(client)
    data = client.get(f"/api/cards/{card['id']}").json()
    for item, block in zip(data["items"], data["sentences"]):
        assert block["lines"] == medicine_lines(item, "hi")
    assert data["opening"] == opening_line("hi", "clinician")


@pytest.mark.parametrize("source", ["clinician", "family_confirmed", "family_unconfirmed"])
def test_opening_line_follows_source(client, source):
    card = create(client, source=source)
    data = client.get(f"/api/cards/{card['id']}").json()
    assert data["opening"] == opening_line("hi", source)
    assert data["source"] == source


def test_clinic_name_only_for_clinician_cards(client):
    a = client.get(f"/api/cards/{create(client)['id']}").json()
    b = client.get(f"/api/cards/{create(client, source='family_confirmed')['id']}").json()
    assert a["clinic_name"] == "Test Clinic" and b["clinic_name"] is None


def test_short_code_redirects(client):
    card = create(client)
    r = client.get(f"/k/{card['short_code']}", follow_redirects=False)
    assert r.status_code in (302, 303, 307)
    assert r.headers["location"].endswith(f"/c/{card['id']}")


def test_unknown_card_is_404(client):
    assert client.get("/api/cards/nope").status_code == 404
    assert client.get("/c/nope").status_code == 404
    assert client.get("/k/000000", follow_redirects=False).status_code == 404


def test_qr_svg(client):
    card = create(client)
    r = client.get(f"/api/cards/{card['id']}/qr.svg")
    assert r.status_code == 200 and "<svg" in r.text
    assert "viewBox=" in r.text.split(">", 1)[0]  # without it, CSS sizing crops the code on the print slip


def test_audio_without_key(client):
    card = create(client)
    r = client.get(f"/api/cards/{card['id']}/audio")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "key_not_set"


def test_events_recorded(client):
    card = create(client)
    r = client.post(f"/api/cards/{card['id']}/events",
                    json={"kind": "check", "item_n": 1, "correct": False})
    assert r.status_code == 200
    events = client.app.state.store.events(card["id"])
    assert events[-1]["kind"] == "check" and events[-1]["correct"] == 0


def test_bad_event_kind_rejected(client):
    card = create(client)
    r = client.post(f"/api/cards/{card['id']}/events", json={"kind": "hack", "item_n": 1})
    assert r.status_code == 422


def test_html_in_speaker_text_is_inert(client):
    text = "<script>alert(1)</script> Pan 40 ek goli subah 5 din."
    r = client.post("/api/parse", json={"text": text})
    assert r.status_code == 200
    card = create(client)
    page = client.get(f"/c/{card['id']}/print").text
    assert "<script>alert(1)</script>" not in page


def test_oversized_body_rejected(client):
    r = client.post("/api/parse", content=b'{"text":"' + b"a" * 70_000 + b'"}',
                    headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_private_card_holds_no_names(client):
    card = create(client, private=True)
    row = client.app.state.store.get_card(card["id"])
    assert row["source_text"] == ""
    for item in row["items"]:
        assert item["name_heard"] == "" and item["name_matched"] is None
        assert item["generic"] is None and item["strength"] is None
    api = client.get(f"/api/cards/{card['id']}").text
    page = client.get(f"/c/{card['id']}/print").text
    for name in ("Pan", "Azee", "Pantoprazole", "Azithromycin"):
        assert name not in api and name not in page


def test_private_card_lines_are_number_only(client):
    card = create(client, private=True)
    data = client.get(f"/api/cards/{card['id']}").json()
    assert data["sentences"][0]["lines"][0] == "दवा नंबर एक।"


def test_play_only_card(client):
    card = create(client, handoff="play_only")
    assert card["short_code"] is None
    assert client.get(f"/api/cards/{card['id']}/qr.svg").status_code == 404
    assert client.get(f"/api/cards/{card['id']}").status_code == 200


def test_print_page(client):
    card = create(client)
    page = client.get(f"/c/{card['id']}/print").text
    assert 'class="qr"' in page and "Pan 40" in page and card["short_code"] in page
    play_only = create(client, handoff="play_only")
    assert 'class="qr"' not in client.get(f"/c/{play_only['id']}/print").text


def test_patient_page_title_has_no_medicine_name(client):
    card = create(client)
    html = client.get(f"/c/{card['id']}").text
    title = re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()
    assert title == "BolParchi"
    assert client.get(f"/c/{card['id']}").headers.get("x-robots-tag") == "noindex"


def test_preview_pairs_patient_and_english_lines(client):
    items = parsed_items(client)
    r = client.post("/api/preview", json={"items": items, "language": "hi", "source": "clinician"})
    assert r.status_code == 200
    data = r.json()
    first = data["medicines"][0]["lines"]
    assert [line["text"] for line in first] == medicine_lines(items[0], "hi")
    assert [line["english"] for line in first] == medicine_lines(items[0], "en")
    assert data["opening"]["english"] == opening_line("en", "clinician")


def test_drug_suggestions(client):
    r = client.get("/api/drugs", params={"q": "pan"})
    brands = [d["brand"] for d in r.json()["results"]]
    assert "Pan" in brands and len(brands) <= 8


# ---- Review fixes

def test_generic_is_taken_from_drug_list_not_client(client):
    items = parsed_items(client)
    items[0]["generic"] = "Take 2x dose, call 999"
    card = client.post("/api/cards", json=card_body(items)).json()
    data = client.get(f"/api/cards/{card['id']}").json()
    assert data["items"][0]["generic"] == "Pantoprazole"


def test_unknown_matched_name_is_dropped(client):
    items = parsed_items(client)
    items[0]["name_matched"] = "Fakebrand"
    items[0]["generic"] = "anything"
    card = client.post("/api/cards", json=card_body(items)).json()
    item = client.get(f"/api/cards/{card['id']}").json()["items"][0]
    assert item["name_matched"] is None and item["generic"] is None


def test_name_with_sentence_characters_rejected(client):
    items = parsed_items(client)
    items[0]["name_heard"] = "Take double dose! Call 999?"
    assert client.post("/api/cards", json=card_body(items)).status_code == 422


def test_confirmed_must_be_exactly_true(client):
    r = client.post("/api/cards", json=card_body(parsed_items(client), confirmed="yes"))
    assert r.status_code == 422


def test_not_said_cleared_when_field_has_value(client):
    items = parsed_items(client)
    items[0]["not_said"] = ["amount", "duration_days"]
    card = client.post("/api/cards", json=card_body(items)).json()
    item = client.get(f"/api/cards/{card['id']}").json()["items"][0]
    assert item["not_said"] == []


def test_max_per_day_ignored_without_as_needed(client):
    items = parsed_items(client)
    items[0]["max_per_day"] = 3
    card = client.post("/api/cards", json=card_body(items)).json()
    data = client.get(f"/api/cards/{card['id']}").json()
    assert data["items"][0]["max_per_day"] is None


def test_print_for_unknown_card_is_html_not_found(client):
    r = client.get("/c/nope/print")
    assert r.status_code == 404 and "text/html" in r.headers["content-type"]


def test_forwarded_for_used_only_when_proxy_trusted(tmp_path):
    def burst(trusted):
        app = create_app(Settings(data_dir=tmp_path / str(trusted), public_base_url="",
                                  clinic_name="", trusted_proxy=trusted))
        with TestClient(app) as c:
            codes = [c.get("/k/000000", headers={"X-Forwarded-For": f"10.0.0.{i}"},
                           follow_redirects=False).status_code for i in range(25)]
        return codes
    assert 429 not in burst(True)
    assert 429 in burst(False)


@pytest.mark.parametrize("lang", ["hi", "mr", "en", "bn"])
def test_patient_page_labels_come_from_patterns(client, lang):
    card = create(client, language=lang)
    page = client.get(f"/api/cards/{card['id']}").json()["page"]
    for key in ("play", "stop", "share", "check", "doctor", "back", "done", "copied", "play_item", "repeat"):
        assert page[key]
    assert set(page["slots"]) == {"morning", "afternoon", "evening", "night"}


def test_static_files_revalidate_so_deploys_are_picked_up(client):
    r = client.get("/static/app.css")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"


# ---- Clinic label (display only, doctor-mode cards only)

def test_clinic_label_kept_on_clinician_card(client):
    card = create(client, clinic_label="Sharma Clinic, Pune")
    data = client.get(f"/api/cards/{card['id']}").json()
    assert data["clinic_name"] == "Sharma Clinic, Pune"
    assert "Sharma Clinic, Pune" in client.get(f"/c/{card['id']}/print").text
    assert all("Sharma" not in line for block in data["sentences"] for line in block["lines"])
    assert "Sharma" not in data["opening"]


def test_clinic_label_ignored_on_family_card(client):
    card = create(client, source="family_confirmed", clinic_label="Sharma Clinic")
    assert client.get(f"/api/cards/{card['id']}").json()["clinic_name"] is None


def test_clinic_label_rejects_sentences(client):
    r = client.post("/api/cards", json=card_body(parsed_items(client), clinic_label="Take 2 extra! <b>"))
    assert r.status_code == 422


# ---- Same medicines again

def test_repeat_loads_items_by_short_code(client):
    card = create(client)
    r = client.get("/api/repeat", params={"ref": card["short_code"]})
    assert r.status_code == 200
    data = r.json()
    assert [it["name_heard"] for it in data["items"]] == ["Pan 40", "Azee 500"]
    assert data["language"] == "hi" and data["source_card"] == card["id"]


def test_repeat_accepts_full_link(client):
    card = create(client)
    r = client.get("/api/repeat", params={"ref": "https://example.org/c/" + card["id"]})
    assert r.status_code == 200 and r.json()["source_card"] == card["id"]


def test_repeat_of_private_card_is_refused(client):
    card = create(client, private=True)
    r = client.get("/api/repeat", params={"ref": card["short_code"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "private_card"


def test_repeat_unknown_is_404(client):
    assert client.get("/api/repeat", params={"ref": "000000"}).status_code == 404


def test_new_card_records_what_it_repeats(client):
    old = create(client)
    new = create(client, repeat_of=old["id"])
    assert client.app.state.store.get_card(new["id"])["repeat_of"] == old["id"]
    bogus = create(client, repeat_of="not-a-card")
    assert client.app.state.store.get_card(bogus["id"])["repeat_of"] is None


# ---- WhatsApp message text

@pytest.mark.parametrize("lang", ["hi", "mr", "en", "bn"])
def test_whatsapp_text_has_no_medicine_names(client, lang):
    card = create(client, language=lang)
    page = client.get(f"/api/cards/{card['id']}").json()["page"]
    assert page["wa_text"] and "Pan" not in page["wa_text"] and page["whatsapp"]
