"""The sweep: stale doses, the two alert rules, push text and the secret-protected route."""
import asyncio
from datetime import datetime, timedelta

import pytest

from app import sweeper
from tests.api_support import Api, check_schema
from tests.turn_support import DAY, IST, pill

TOKEN = "ExponentPushToken[guardian]"


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


@pytest.fixture
def api(tmp_path):
    a = Api(tmp_path, sweep_secret="s3cret")
    a.register("patient")
    a.register("guardian", "guardian")
    a.pair()
    a.call("guardian", "PATCH", "/device", json={"push_token": TOKEN})
    return a


def regimen(api, item, start_day=3, stock=None):
    pid = api.store.list_patients()[0]["id"]
    med = api.store.save_medicines(pid, [{"item": item, "schedulable": True, "source": "voice"}],
                                   datetime(2026, 12, start_day).date())[0]
    if stock is not None:
        api.store.stock_change(med["id"], stock, "seed", DAY)
    return med


def sweep(api, when):
    return sweeper.run_sweep(api.app.state.ctx, when)


def alerts(api, kind=None):
    pid = api.store.list_patients()[0]["id"]
    return [a for a in api.store.list_alerts(pid) if kind in (None, a["kind"])]


def test_one_missed_and_one_not_confirmed_make_one_alert_with_both_counts(api):
    regimen(api, pill("Pan", slots=("morning",), duration_days=30))
    result = sweep(api, at(5, 12))
    assert result["doses_marked_missed"] == 2 and result["alerts_created"] == 1
    alert = alerts(api, "missed_doses")[0]
    assert alert["payload"] == {"missed_count": 1, "not_confirmed_count": 1, "window_hours": 48}
    body = api.push.messages[0]["body"]
    assert "not confirmed" in body and "Pan" not in body and api.push.messages[0]["title"] == "BolParchi"
    assert api.push.messages[0]["data"] == {"alert_id": alert["id"], "kind": "missed_doses"}
    assert alerts(api)[0]["delivered_at"] is not None


def test_second_sweep_the_same_local_day_adds_no_alert(api):
    regimen(api, pill("Pan", slots=("morning",), duration_days=30))
    sweep(api, at(5, 12))
    again = sweep(api, at(5, 15))
    assert again["alerts_created"] == 0 and len(alerts(api, "missed_doses")) == 1


def test_doses_not_yet_three_hours_late_raise_nothing(api):
    api.call("patient", "PATCH", "/patient", json={"slot_times": {
        "morning": "09:00", "afternoon": "10:00", "evening": "18:00", "night": "21:00"}})
    regimen(api, pill("Pan", slots=("morning", "afternoon"), duration_days=30), start_day=5)
    result = sweep(api, at(5, 12))
    assert result["alerts_created"] == 0 and alerts(api) == []


def test_rolling_window_crosses_local_midnight_but_alerts_are_per_local_day(api):
    regimen(api, pill("Pan", slots=("evening", "night"), duration_days=30))
    first = sweep(api, at(5, 23, 30))
    assert first["alerts_created"] == 1
    assert alerts(api, "missed_doses")[0]["payload"]["missed_count"] == 2
    assert sweep(api, at(6, 0, 30))["alerts_created"] == 1
    assert sweep(api, at(6, 1, 0))["alerts_created"] == 0


def test_a_pending_dose_a_day_old_becomes_missed(api):
    regimen(api, pill("Pan", slots=("morning",), duration_days=1), start_day=4)
    sweep(api, at(5, 9))
    pid = api.store.list_patients()[0]["id"]
    assert [d["status"] for d in api.store.list_doses(pid, DAY.date() - timedelta(days=1), DAY.date())] == ["missed"]


def test_low_stock_alerts_once_and_again_only_after_stock_rises(api):
    med = regimen(api, pill("Pan", slots=("morning",), duration_days=30), start_day=5, stock=3)
    assert sweep(api, at(5, 9))["alerts_created"] == 1
    low = alerts(api, "low_stock")
    assert low[0]["payload"] == {"medicine_id": med["id"], "days_left": 3}
    assert sweep(api, at(5, 10))["alerts_created"] == 0
    api.store.stock_change(med["id"], 30, "pack", at(5, 11))
    api.store.stock_change(med["id"], -31, "dose", at(5, 12))
    assert sweep(api, at(5, 13))["alerts_created"] == 1
    assert len(alerts(api, "low_stock")) == 2
    assert "Pan" not in "".join(m["body"] for m in api.push.messages)


def test_medicine_with_no_stock_ever_entered_does_not_alert(api):
    regimen(api, pill("Pan", slots=("morning",), duration_days=30), start_day=5)
    assert sweep(api, at(5, 9))["alerts_created"] == 0


def test_guardian_without_a_push_token_still_gets_the_alert_stored(api):
    api.call("guardian", "PATCH", "/device", json={"push_token": None})
    regimen(api, pill("Pan", slots=("morning",), duration_days=30))
    result = sweep(api, at(5, 12))
    assert result["alerts_created"] == 1 and result["pushes_sent"] == 0 and api.push.messages == []
    assert alerts(api)[0]["delivered_at"] is None


def test_dead_push_token_is_cleared(api):
    api.push.dead.add(TOKEN)
    regimen(api, pill("Pan", slots=("morning",), duration_days=30))
    result = sweep(api, at(5, 12))
    assert result["pushes_sent"] == 0
    assert api.call("guardian", "GET", "/me").json()["device"]["has_push_token"] is False


def test_undelivered_patient_alert_is_pushed_by_the_sweep(api):
    pid = api.store.list_patients()[0]["id"]
    api.store.add_alert(pid, "patient_request", {}, DAY)
    result = sweep(api, DAY)
    assert result["alerts_created"] == 0 and result["pushes_sent"] == 1
    assert api.push.messages[0]["data"]["kind"] == "patient_request"
    assert api.push.messages[0]["body"] == "Someone you look after asked for your help."


@pytest.mark.parametrize("secret", [None, "", "wrong"])
def test_sweep_route_needs_the_secret(api, secret):
    headers = {"X-Sweep-Secret": secret} if secret is not None else {}
    assert api.client.post("/api/v2/internal/sweep", headers=headers).status_code == 401


def test_sweep_route_runs_and_is_off_without_a_configured_secret(api, tmp_path):
    r = api.client.post("/api/v2/internal/sweep", headers={"X-Sweep-Secret": "s3cret"})
    assert r.status_code == 200
    check_schema("SweepResult", r.json())
    off = Api(tmp_path / "off")
    assert off.client.post("/api/v2/internal/sweep", headers={"X-Sweep-Secret": ""}).status_code == 401


def test_sweep_loop_runs_until_cancelled(api):
    regimen(api, pill("Pan", slots=("morning",), duration_days=30))
    api.clock.current = at(5, 12)

    async def run():
        task = asyncio.create_task(sweeper.sweep_loop(api.app.state.ctx, interval_s=0.01))
        await asyncio.sleep(0.3)
        task.cancel()

    asyncio.run(run())
    assert len(alerts(api, "missed_doses")) == 1


def test_overlapping_sweeps_raise_one_missed_alert(api, monkeypatch):
    regimen(api, pill("Pan", slots=("morning",), duration_days=30))
    monkeypatch.setattr(sweeper, "_all_alerts", lambda store, patient_id: [])
    sweep(api, at(5, 12))
    sweep(api, at(5, 12, 1))
    assert len(alerts(api, "missed_doses")) == 1


def test_a_medicines_own_time_moves_its_missed_dose_sweep_and_alert_count_only(api):
    regimen(api, pill("Pan", slots=("morning",), duration_days=30), start_day=5)
    late = regimen(api, pill("Dolo", slots=("morning",), duration_days=30), start_day=5)
    api.store.set_medicine_times(late["id"], {"morning": "10:30"})
    assert sweep(api, at(5, 12))["alerts_created"] == 0 and alerts(api) == []
    assert sweep(api, at(6, 9))["doses_marked_missed"] == 1
    pid = api.store.list_patients()[0]["id"]
    rows = {d["medicine_id"]: d["status"] for d in api.store.list_doses(pid, DAY.date(), DAY.date())}
    assert rows == {late["id"]: "pending", **{m["id"]: "missed" for m in api.store.list_medicines(pid)
                                              if m["id"] != late["id"]}}
