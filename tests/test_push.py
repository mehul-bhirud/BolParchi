import json

import httpx

from app.push import send


def messages(n):
    return [{"to": f"ExponentPushToken[{i}]", "title": "t", "body": "b", "data": {"i": i}} for i in range(n)]


def client_for(respond):
    """A client whose transport records each decoded request body and answers via `respond(batch)`."""
    posts = []

    def handler(request):
        batch = json.loads(request.content)
        posts.append((str(request.url), batch))
        return respond(batch)

    return httpx.Client(transport=httpx.MockTransport(handler)), posts


def ok(batch):
    return httpx.Response(200, json={"data": [{"status": "ok", "id": f"id{i}"} for i, _ in enumerate(batch)]})


def test_250_messages_go_out_as_batches_of_100_100_50():
    client, posts = client_for(ok)
    tickets = send(messages(250), client=client)
    assert [len(batch) for _, batch in posts] == [100, 100, 50]
    assert {url for url, _ in posts} == {"https://exp.host/--/api/v2/push/send"}
    assert len(tickets) == 250 and all(t["status"] == "ok" for t in tickets)
    assert tickets[100]["to"] == "ExponentPushToken[100]"


def test_error_ticket_surfaces_and_dead_token_is_flagged():
    def respond(batch):
        return httpx.Response(200, json={"data": [
            {"status": "ok", "id": "a"},
            {"status": "error", "message": "bad", "details": {"error": "DeviceNotRegistered"}},
            {"status": "error", "message": "too big", "details": {"error": "MessageTooBig"}},
        ]})

    client, _ = client_for(respond)
    ok_ticket, dead, other = send(messages(3), client=client)
    assert ok_ticket["status"] == "ok" and not ok_ticket.get("dead_token")
    assert dead["status"] == "error" and dead["dead_token"] is True and dead["to"] == "ExponentPushToken[1]"
    assert other["status"] == "error" and not other.get("dead_token")


def test_transport_error_gives_failed_tickets_and_no_exception():
    def handler(request):
        raise httpx.ConnectError("down")

    tickets = send(messages(3), client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert len(tickets) == 3 and all(t["status"] == "error" and t["failed"] for t in tickets)


def test_service_error_status_gives_failed_tickets():
    client, _ = client_for(lambda batch: httpx.Response(503, json={"errors": [{"code": "X", "message": "m"}]}))
    tickets = send(messages(2), client=client)
    assert all(t["failed"] for t in tickets)


def test_no_messages_makes_no_request():
    client, posts = client_for(ok)
    assert send([], client=client) == [] and posts == []
