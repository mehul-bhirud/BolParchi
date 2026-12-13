"""Translation script: spend cap, resume after a crash, retry rules. Uses a fake client."""
import json
import sys

import httpx
import pytest

from tests.conftest import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import translate_facts as tf  # noqa: E402


def fact(fid, en, **langs):
    return {"id": fid, "en": en, "hi": "", "mr": "", "bn": "", **langs}


def table():
    return {"version": 1, "fields": ["uses"], "generics": {"A": {"slug": "a", "parts": ["A"], "facts": {
        "uses": fact("a.uses", "For acid."),
        "avoid": {"id": "b.avoid", "same_as": "a.uses"},
    }}}}


class FakeResponse:
    def __init__(self, status=200, text="x"):
        self.status_code, self.text, self._t = status, text, text

    def json(self):
        return {"translated_text": self._t}


class FakeClient:
    def __init__(self, outcomes=None):
        self.calls = []
        self.outcomes = list(outcomes or [])

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append(json["target_language_code"])
        out = self.outcomes.pop(0) if self.outcomes else FakeResponse(text="t-" + json["target_language_code"])
        if isinstance(out, Exception):
            raise out
        return out


def go(tmp_path, tbl, client, cap=tf.DEFAULT_CAP, langs=("hi", "mr", "bn")):
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(tbl), encoding="utf-8")
    res = tf.run(tbl, path, tmp_path / "d" / "spend.log", client=client, key="k",
                 model="sarvam-translate:v1", cap=cap, langs=list(langs))
    return res, json.loads(path.read_text(encoding="utf-8"))


def test_all_translated_makes_no_calls(tmp_path):
    tbl = table()
    tbl["generics"]["A"]["facts"]["uses"].update(hi="h", mr="m", bn="b")
    client = FakeClient()
    res, _ = go(tmp_path, tbl, client)
    assert client.calls == [] and res["calls"] == 0


def test_cap_stops_before_the_call_and_keeps_earlier_work(tmp_path):
    client = FakeClient()
    res, saved = go(tmp_path, table(), client, cap=len("For acid.") * 2)
    assert len(client.calls) == 2 and res["stopped"]
    assert saved["generics"]["A"]["facts"]["uses"]["hi"] == "t-hi-IN"
    assert saved["generics"]["A"]["facts"]["uses"]["bn"] == ""


def test_cap_counts_spend_from_earlier_runs(tmp_path):
    client = FakeClient()
    go(tmp_path, table(), client, cap=len("For acid.") * 3)
    again = FakeClient()
    res, _ = go(tmp_path, table(), again, cap=len("For acid.") * 3)
    assert again.calls == [] and res["stopped"]


def test_rerun_translates_only_missing_languages(tmp_path):
    tbl = table()
    tbl["generics"]["A"]["facts"]["uses"].update(hi="h", mr="m")
    client = FakeClient()
    _, saved = go(tmp_path, tbl, client)
    assert client.calls == ["bn-IN"]
    assert saved["generics"]["A"]["facts"]["avoid"] == {"id": "b.avoid", "same_as": "a.uses"}


def test_4xx_is_not_retried(tmp_path):
    client = FakeClient([FakeResponse(400, "bad input")])
    res, _ = go(tmp_path, table(), client)
    assert len(client.calls) == 1 and "400" in res["stopped"]


def test_network_error_is_retried_once(tmp_path):
    client = FakeClient([httpx.ConnectError("down")])
    res, saved = go(tmp_path, table(), client, langs=("hi",))
    assert len(client.calls) == 2 and res["stopped"] is None
    assert saved["generics"]["A"]["facts"]["uses"]["hi"] == "t-hi-IN"


def test_timeout_after_sending_is_not_retried_and_counts_as_spent(tmp_path):
    client = FakeClient([httpx.ReadTimeout("slow")])
    res, _ = go(tmp_path, table(), client, langs=("hi",))
    assert len(client.calls) == 1 and res["stopped"]
    assert tf.spent_in_log(tmp_path / "d" / "spend.log") == len("For acid.")


def test_oversize_text_is_refused_without_a_call():
    client = FakeClient()
    with pytest.raises(tf.TranslateError):
        tf.translate_text("x" * 2001, "hi", client=client, key="k", model="sarvam-translate:v1")
    assert client.calls == []
