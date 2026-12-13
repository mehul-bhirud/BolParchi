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
