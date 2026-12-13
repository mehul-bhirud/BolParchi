"""Shared fakes for model tests: patient medicines, settings with a key and a fake OpenRouter transport."""
import json

import httpx

from app.config import Settings
from tests.conftest import make_item

MEDS = [{"id": "m-pan-1", "brand": "Pan", "item": make_item(name_heard="Pan", name_core="Pan", name_matched="Pan")},
        {"id": "m-dolo-2", "brand": "Dolo", "item": make_item(name_heard="Dolo", name_core="Dolo", name_matched="Dolo")}]


def settings(**kw):
    return Settings(data_dir=".", public_base_url="", clinic_name="", openrouter_api_key="k", **kw)


def client_for(body=None, status=200, raises=None):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if raises:
            raise raises
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def chat_body(obj):
    """An OpenRouter chat reply whose content is `obj` as JSON."""
    return {"choices": [{"message": {"role": "assistant", "content": json.dumps(obj)}, "finish_reason": "stop"}]}


_START_RX = {"action": {"tool": "start_prescription", "medicine_ids": [], "slot": None, "time": None,
                        "taken": None, "kind": None},
             "free_text": None, "fact_ids": [], "medicine_refs": [], "clinical": False}


def client_script(*objs):
    """A fake OpenRouter that answers its dictation and revise calls in order with each object.

    The router call that picks the prescription tool is answered apart, and every request is recorded."""
    seen, queue = [], list(objs)

    def handler(request):
        body = json.loads(request.content)
        if body["response_format"]["json_schema"]["name"] == "answer":
            return httpx.Response(200, json=chat_body(_START_RX))
        seen.append(body)
        return httpx.Response(200, json=chat_body(queue.pop(0)))

    return httpx.Client(transport=httpx.MockTransport(handler)), seen
