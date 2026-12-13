"""The periodic sweep: close stale doses, raise guardian alerts and send pushes."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app import push
from app.agent import replies, rules
from app.domain import doses as dose_rules
from app.domain import escalation, schedule
from app.domain import stock as stock_rules

LOOKBACK_DAYS = 4
PUSH_TITLE = "BolParchi"
# Urgent pushes: no channelId (a missing channel hides the notification on Android) and no critical level.
URGENT_PUSH = {"priority": "high", "sound": "default", "interruptionLevel": "time-sensitive"}
_LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)
log = logging.getLogger("bolparchi.sweeper")


def _local_day(moment, tz):
    return moment.astimezone(schedule.zone(tz)).date()


def _all_alerts(store, patient_id):
    return store.list_alerts(patient_id, _LONG_AGO)


def _sweep_doses(store, patient, now):
    """Create the doses of the last days, mark stale pending ones missed, return (rows, marked)."""
    today = _local_day(now, patient["tz"])
    for back in range(2, -1, -1):
        store.ensure_doses(patient["id"], today - timedelta(days=back))
    rows = store.list_doses(patient["id"], today - timedelta(days=LOOKBACK_DAYS), today)
    pending = [d for d in rows if d["status"] == "pending"]
    stale = dose_rules.expired(pending, now, patient["slot_times"], patient["tz"])
    for dose in stale:
        store.set_dose_status(dose["id"], "missed", now, "system")
    return store.list_doses(patient["id"], today - timedelta(days=LOOKBACK_DAYS), today), len(stale)


def _missed_alert(store, settings, patient, rows, now):
    counts = escalation.alert_counts(rows, now, patient["slot_times"], patient["tz"])
    today = _local_day(now, patient["tz"])
    alerted = any(a["kind"] == "missed_doses" and
                  _local_day(datetime.fromisoformat(a["created_at"]), patient["tz"]) == today
                  for a in _all_alerts(store, patient["id"]))
    if not escalation.missed_alert_due(counts, alerted, settings.missed_alert_threshold):
        return 0
    made = store.add_alert(patient["id"], "missed_doses",
                           {"missed_count": counts["missed"], "not_confirmed_count": counts["not_confirmed"],
                            "window_hours": int(escalation.ROLLING_WINDOW.total_seconds() // 3600)}, now,
                           dedupe_key=f"missed:{today.isoformat()}")
    return 1 if made else 0


def _low_stock_alerts(store, settings, patient, now):
    made = 0
    for med in store.list_medicines(patient["id"]):
        units = store.stock_get(med["id"])
        if units is None or not stock_rules.is_countable(med["item"]):
            continue
        if not store.stock_added(med["id"]):
            continue
        events = store.stock_events(med["id"])
        last = None
        for alert in _all_alerts(store, patient["id"]):
            if alert["kind"] == "low_stock" and alert["payload"].get("medicine_id") == med["id"]:
                last = alert
        since_rise = last is not None and not any(
            e["delta"] > 0 and e["created_at"] > last["created_at"] for e in events)
        days = stock_rules.days_left(units, med["item"])
        if escalation.low_stock_due(days, settings.low_stock_days, since_rise):
            refill = max((e["id"] for e in events if e["delta"] > 0), default=0)
            if store.add_alert(patient["id"], "low_stock", {"medicine_id": med["id"], "days_left": days}, now,
                               dedupe_key=f"low_stock:{med['id']}:{refill}"):
                made += 1
    return made


def _alert_text(store, alert, language):
    """Fixed-pattern push text. Patient messages add their quoted words and, for medicine_out, the medicine name."""
    kind, payload = alert["kind"], alert["payload"]
    if kind == "missed_doses":
        fields = {"missed": payload.get("missed_count", 0), "not_confirmed": payload.get("not_confirmed_count", 0)}
        return " ".join(replies.build("alert.missed_doses", language, **fields))
    if kind == "patient_request":
        kind = "need_help"
    med = store.get_medicine(payload["medicine_id"]) if kind == "medicine_out" and payload.get("medicine_id") else None
    if med:
        lines = replies.build("alert.medicine_out_named", language, item=med["item"])
    else:
        lines = replies.build("alert." + kind, language)
    if payload.get("words"):
        lines += replies.build("alert.words", language, words=payload["words"])
    return " ".join(lines)


def _is_urgent(alert):
    return alert["kind"] == "patient_request" or alert["kind"] in rules.URGENT_KINDS


def _message(alert, device, store):
    msg = {"to": device["push_token"], "title": PUSH_TITLE, "body": _alert_text(store, alert, device["language"]),
           "data": {"alert_id": alert["id"], "kind": alert["kind"]}}
    if _is_urgent(alert):
        msg.update(URGENT_PUSH)
    return msg


def send_pushes(ctx, patient, now):
    """Push every recent undelivered alert to guardian devices with a token; return the ok count."""
    store = ctx.store
    devices = [d for d in store.list_devices(patient["id"], "guardian") if d["push_token"]]
    alerts = [a for a in store.list_alerts(patient["id"], now - escalation.ROLLING_WINDOW)
              if a["delivered_at"] is None]
    if not devices or not alerts:
        return 0
    messages, owners = [], []
    for alert in alerts:
        for device in devices:
            messages.append(_message(alert, device, store))
            owners.append((alert, device))
    tickets = push.send(messages, client=ctx.push_client)
    sent, delivered = 0, set()
    for (alert, device), ticket in zip(owners, tickets):
        if ticket.get("status") == "ok":
            sent += 1
            delivered.add(alert["id"])
        elif ticket.get("dead_token"):
            store.update_device(device["id"], push_token=None)
        else:
            log.warning("push failed for alert %s: %s", alert["id"], ticket.get("message"))
    for alert_id in delivered:
        store.mark_alert_delivered(alert_id, now)
    return sent


def run_sweep(ctx, now) -> dict:
    """One pass over every patient. Returns the counts the sweep route reports."""
    marked = created = sent = 0
    for patient in ctx.store.list_patients():
        rows, stale = _sweep_doses(ctx.store, patient, now)
        marked += stale
        created += _missed_alert(ctx.store, ctx.settings, patient, rows, now)
        created += _low_stock_alerts(ctx.store, ctx.settings, patient, now)
        sent += send_pushes(ctx, patient, now)
    return {"now": now.astimezone(timezone.utc).isoformat(timespec="seconds"),
            "doses_marked_missed": marked, "alerts_created": created, "pushes_sent": sent}


async def sweep_loop(ctx, interval_s=None):
    """Run the sweep every SWEEP_INTERVAL_S seconds until cancelled; a failed pass is logged."""
    interval = interval_s if interval_s is not None else ctx.settings.sweep_interval_s
    while True:
        try:
            await asyncio.to_thread(run_sweep, ctx, ctx.clock.now())
        except Exception:
            log.exception("sweep failed")
        await asyncio.sleep(interval)
