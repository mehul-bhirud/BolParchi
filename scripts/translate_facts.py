"""Fill hi, mr, bn text in drug_facts.json with Sarvam Translate, under a hard spend cap."""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

URL = "https://api.sarvam.ai/translate"
CODES = {"hi": "hi-IN", "mr": "mr-IN", "bn": "bn-IN"}
MODEL_LIMITS = {"sarvam-translate:v1": 2000, "mayura:v1": 1000}
RUPEES_PER_CHAR = 2 / 1000
DEFAULT_CAP = 37500


class CapReached(Exception):
    pass


class TranslateError(Exception):
    pass


class BilledError(TranslateError):
    """The request reached Sarvam, so its characters count as spent."""


def rupees(chars: int) -> float:
    return chars * RUPEES_PER_CHAR


def translate_text(text: str, target: str, *, client, key: str, model: str) -> str:
    """One Sarvam call; retries once on a network error, never on a 4xx."""
    limit = MODEL_LIMITS.get(model, 1000)
    if len(text) > limit:
        raise TranslateError(f"text of {len(text)} chars is over the {limit} limit for {model}")
    body = {"input": text, "source_language_code": "en-IN",
            "target_language_code": CODES[target], "model": model}
    headers = {"api-subscription-key": key, "Content-Type": "application/json"}
    for attempt in (1, 2):
        try:
            resp = client.post(URL, json=body, headers=headers, timeout=30)
            break
        except (httpx.ConnectError, httpx.ConnectTimeout):
            # Not sent, so not billed: safe to retry once.
            if attempt == 2:
                raise TranslateError("network error after one retry") from None
        except httpx.TransportError:
            raise BilledError("network error after sending; not retried") from None
    if resp.status_code >= 400:
        raise TranslateError(f"HTTP {resp.status_code}: {resp.text}")
    try:
        return resp.json()["translated_text"]
    except (ValueError, KeyError):
        raise BilledError("response had no translated_text") from None


def spent_in_log(log_path: Path) -> int:
    """Characters already spent, summed from per-call lines of earlier runs."""
    total = 0
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 7 and parts[1] == "call":
                total += int(parts[4])
    return total


def pending(table: dict, langs: list[str]) -> list[tuple[dict, str]]:
    """(fact, lang) pairs still empty; references are never translated."""
    out = []
    for entry in table["generics"].values():
        for fact in entry["facts"].values():
            if "same_as" in fact:
                continue
            for lang in langs:
                if not (fact.get(lang) or "").strip():
                    out.append((fact, lang))
    return out


def save(table: dict, path: Path) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run(table, facts_path, log_path, *, client, key, model, cap, langs, limit=None) -> dict:
    """Translate pending facts; stops before any call that would pass the cap."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    total = spent_in_log(log_path)
    start_total = total
    done = 0
    result = {"calls": 0, "chars": 0, "stopped": None}
    with open(log_path, "a", encoding="utf-8") as log:
        try:
            for fact, lang in pending(table, langs):
                if limit is not None and done >= limit:
                    break
                src = fact["en"]
                if total + len(src) > cap:
                    result["stopped"] = f"cap of {cap} chars would be passed at {fact['id']} {lang}"
                    break
                try:
                    fact[lang] = translate_text(src, lang, client=client, key=key, model=model)
                except TranslateError as exc:
                    result["stopped"] = f"{fact['id']} {lang}: {exc}"
                    if isinstance(exc, BilledError):
                        total += len(src)
                        log.write(f"{_stamp()}\tcall\t{fact['id']}\t{lang}\t{len(src)}\t"
                                  f"{rupees(len(src)):.3f}\t{total}\t{rupees(total):.3f}\n")
                    break
                total += len(src)
                done += 1
                log.write(f"{_stamp()}\tcall\t{fact['id']}\t{lang}\t{len(src)}\t{rupees(len(src)):.3f}"
                          f"\t{total}\t{rupees(total):.3f}\n")
                log.flush()
                save(table, facts_path)
        finally:
            save(table, facts_path)
            result["calls"], result["chars"] = done, total - start_total
            log.write(f"{_stamp()}\ttotal\trun\t-\t{total - start_total}\t"
                      f"{rupees(total - start_total):.3f}\t{total}\t{rupees(total):.3f}\n")
    return result


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--facts", default=str(ROOT / "app/data/drug_facts.json"))
    p.add_argument("--log", default=str(ROOT / "data/sarvam_spend.log"))
    p.add_argument("--langs", default="hi,mr,bn")
    p.add_argument("--model", default="sarvam-translate:v1")
    p.add_argument("--cap-chars", type=int, default=DEFAULT_CAP)
    p.add_argument("--limit", type=int)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    langs = [x for x in args.langs.split(",") if x]
    bad = [x for x in langs if x not in CODES]
    if bad:
        print(f"unknown languages: {bad}")
        return 2
    facts_path, log_path = Path(args.facts), Path(args.log)
    table = json.loads(facts_path.read_text(encoding="utf-8"))
    todo = pending(table, langs)
    chars = sum(len(f["en"]) for f, _ in todo)
    if args.dry_run:
        print(f"{len(todo)} translations, {chars} chars, about {rupees(chars):.2f} rupees; "
              f"already spent {spent_in_log(log_path)} chars; cap {args.cap_chars}")
        return 0

    from app.config import load_settings
    key = load_settings().sarvam_api_key
    if not key:
        print("SARVAM_API_KEY is not set")
        return 2
    with httpx.Client() as client:
        result = run(table, facts_path, log_path, client=client, key=key, model=args.model,
                     cap=args.cap_chars, langs=langs, limit=args.limit)
    print(f"{result['calls']} calls, {result['chars']} chars, {rupees(result['chars']):.2f} rupees")
    if result["stopped"]:
        print(f"stopped: {result['stopped']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
