import asyncio
import pytest
import pytest_asyncio
from aiohttp import WSMsgType
from linuxshare_calls.server import CONFIG, Config, make_app, ROOMS, end

pytestmark = pytest.mark.asyncio
KEY = "test-creation-key-" + "x" * 32


@pytest_asyncio.fixture
async def service(aiohttp_client):
    config = Config("http://127.0.0.1:1", KEY, development=True)
    app = make_app(config)
    client = await aiohttp_client(app)
    config.origin = str(client.make_url("/")).rstrip("/")
    client.session.headers["Origin"] = config.origin
    yield client, app


async def create(client):
    response = await client.post(
        "/api/create", headers={"Authorization": "Bearer " + KEY}, json={}
    )
    assert response.status == 200
    return await response.json()


async def attach(client, data, role, token=None):
    ws = await client.ws_connect("/ws")
    await ws.send_json(
        {"room": data["room"], "role": role, "token": token or data["token"]}
    )
    hello = await ws.receive_json(timeout=2)
    assert hello["type"] == "hello"
    return ws


async def pair(client):
    data = await create(client)
    host = await attach(client, data, "host")
    response = await client.post(
        "/api/join",
        json={
            "room": data["room"],
            "invitation": data["invitation"],
            "name": "<script>not markup</script>",
        },
    )
    guest_data = await response.json()
    guest = await attach(client, guest_data, "guest")
    assert (await host.receive_json(timeout=2))["type"] == "waiting"
    return data, host, guest, guest_data


async def approve(host, guest):
    await host.send_json({"type": "approve"})
    assert (await host.receive_json(timeout=2))["type"] == "approved"
    assert (await guest.receive_json(timeout=2))["type"] == "approved"
    await host.send_json({"type": "ready"})
    await guest.send_json({"type": "ready"})
    assert (await host.receive_json(timeout=2))["type"] == "negotiate"


async def test_no_creation_without_key_or_with_bad_origin(service):
    client, _ = service
    assert (await client.post("/api/create", json={})).status == 403
    assert (
        await client.post(
            "/api/create",
            headers={
                "Origin": "https://evil.example",
                "Authorization": "Bearer " + KEY,
            },
            json={},
        )
    ).status == 403
    assert (await client.get("/", headers={"Host": "evil.example"})).status == 403


async def test_headers_assets_and_no_remote_scripts(service):
    client, _ = service
    response = await client.get("/")
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert (await client.get("/assets/server.py")).status == 404
    assert (await client.get("/assets/app.js")).status == 200


async def test_two_roles_signal_only_after_approval_and_readiness(service):
    client, _ = service
    data, host, guest, _ = await pair(client)
    await approve(host, guest)
    await host.send_json({"type": "offer", "sdp": "test-offer", "ignored": "secret"})
    assert await guest.receive_json(timeout=2) == {"type": "offer", "sdp": "test-offer"}
    await guest.send_json({"type": "answer", "sdp": "test-answer"})
    assert await host.receive_json(timeout=2) == {
        "type": "answer",
        "sdp": "test-answer",
    }
    await host.send_json({"type": "end"})
    assert (await guest.receive_json(timeout=2))["type"] == "ended"


async def test_unapproved_guest_cannot_signal(service):
    client, app = service
    data, host, guest, _ = await pair(client)
    await guest.send_json({"type": "offer", "sdp": "attack"})
    await guest.receive(timeout=2)
    await asyncio.sleep(0.05)
    assert data["room"] not in app[ROOMS].items
    await host.close()


async def test_guest_cannot_approve_themselves(service):
    client, app = service
    data, host, guest, _ = await pair(client)
    await guest.send_json({"type": "approve"})
    await guest.receive(timeout=2)
    await asyncio.sleep(0.05)
    assert data["room"] not in app[ROOMS].items
    await host.close()


async def test_end_revokes_tokens_and_link_before_closing_sockets(service):
    client, app = service
    data, host, guest, guest_data = await pair(client)
    response = await client.post(
        "/api/end", json={"room": data["room"], "token": data["token"]}
    )
    assert response.status == 200
    assert data["room"] not in app[ROOMS].items
    replay = await client.post(
        "/api/join",
        json={"room": data["room"], "invitation": data["invitation"], "name": "Replay"},
    )
    assert replay.status == 403
    retry = await client.ws_connect("/ws")
    await retry.send_json(
        {"room": data["room"], "role": "guest", "token": guest_data["token"]}
    )
    assert (await retry.receive(timeout=2)).type == WSMsgType.CLOSE
    await host.close()
    await guest.close()


async def test_duplicate_host_cannot_kick_original(service):
    client, app = service
    data = await create(client)
    host = await attach(client, data, "host")
    second = await client.ws_connect("/ws")
    await second.send_json(
        {"room": data["room"], "role": "host", "token": data["token"]}
    )
    assert (await second.receive(timeout=2)).type == WSMsgType.CLOSE
    assert data["room"] in app[ROOMS].items
    await host.send_json({"type": "ping"})
    assert (await host.receive_json(timeout=2))["type"] == "lease"
    await host.close()


async def test_host_disconnect_ends_guest_and_prevents_reconnect(service):
    client, app = service
    data, host, guest, _ = await pair(client)
    await host.close()
    assert (await guest.receive_json(timeout=2))["type"] == "ended"
    assert data["room"] not in app[ROOMS].items


async def test_invalid_guest_end_token_cannot_revoke_host(service):
    client, app = service
    data, host, guest, guest_data = await pair(client)
    response = await client.post(
        "/api/end", json={"room": data["room"], "token": guest_data["token"]}
    )
    assert response.status == 403
    assert data["room"] in app[ROOMS].items
    await host.close()
    await guest.close()


async def test_expiry_closes_existing_sockets(service):
    client, app = service
    data, host, guest, _ = await pair(client)
    room = app[ROOMS].items[data["room"]]
    room.end_at = 0
    assert (await guest.receive_json(timeout=3))["type"] == "ended"
    assert data["room"] not in app[ROOMS].items
    await host.close()


async def test_restart_cleanup_invalidates_rooms(service):
    client, app = service
    data = await create(client)
    host = await attach(client, data, "host")
    await end(app, app[ROOMS].items[data["room"]], "Service stopping")
    assert (await host.receive_json(timeout=2))["type"] == "ended"
    assert not app[ROOMS].items


def _fake_request(app, remote, forwarded=None):
    from types import SimpleNamespace

    from multidict import CIMultiDict

    lines = [forwarded] if isinstance(forwarded, str) else forwarded or []
    headers = CIMultiDict(("X-Forwarded-For", line) for line in lines)
    return SimpleNamespace(app=app, remote=remote, headers=headers)


async def test_rate_limit_key_uses_proxy_address_only_when_trusted():
    from linuxshare_calls.server import client_address

    config = Config("http://127.0.0.1:1", KEY, development=True, trust_proxy=True)
    app = make_app(config)
    # A client-supplied entry is ignored; the proxy-appended last one is used.
    request = _fake_request(app, "127.0.0.1", "6.6.6.6, 203.0.113.9")
    assert client_address(request) == "203.0.113.9"
    # Forwarded headers from non-loopback peers are never trusted.
    assert client_address(_fake_request(app, "198.51.100.1", "1.2.3.4")) == (
        "198.51.100.1"
    )
    config.trust_proxy = False
    assert client_address(request) == "127.0.0.1"


async def test_limit_is_per_client_and_forgets_idle_buckets():
    from linuxshare_calls.server import Limit

    limit = Limit()
    assert all(limit.allow("a", maximum=3) for _ in range(3))
    assert not limit.allow("a", maximum=3)
    assert limit.allow("b", maximum=3)  # One noisy client does not block others.
    # Simulate an idle bucket and the next once-a-second sweep.
    limit.next_sweep = 0
    limit.hits["a"] = type(limit.hits["a"])(t - 120 for t in limit.hits["a"])
    limit.allow("c")
    assert "a" not in limit.hits and "a" not in limit.windows


async def test_rate_limit_key_normalises_addresses():
    from linuxshare_calls.server import client_address

    config = Config("http://127.0.0.1:1", KEY, development=True, trust_proxy=True)
    app = make_app(config)

    def key(*lines):
        return client_address(_fake_request(app, "127.0.0.1", list(lines)))

    # A proxy that adds its own header line must win over the client's line.
    assert key("6.6.6.6", "203.0.113.9") == "203.0.113.9"
    # One IPv6 subscriber usually controls a whole /64.
    assert key("2001:db8:1:2::1") == key("2001:db8:1:2:ffff::9") == "2001:db8:1:2::/64"
    assert key("2001:db8:1:3::1") != key("2001:db8:1:2::1")
    assert key("::ffff:203.0.113.9") == "203.0.113.9"
    assert key("not an address") == key() == "127.0.0.1"


async def test_other_visitors_cannot_exhaust_websockets(aiohttp_client):
    config = Config("http://127.0.0.1:1", KEY, development=True, trust_proxy=True)
    app = make_app(config)
    client = await aiohttp_client(app)
    config.origin = str(client.make_url("/")).rstrip("/")
    client.session.headers["Origin"] = config.origin
    for number in range(120):
        ws = await client.ws_connect(
            "/ws", headers={"X-Forwarded-For": f"203.0.113.{number % 3}"}
        )
        await ws.close()
    data = await create(client)
    host = await attach(client, data, "host")  # Previously HTTP 429 for everyone.
    await host.close()


async def test_unauthenticated_sockets_are_bounded_and_released(service):
    from linuxshare_calls.server import PENDING, PENDING_PER_CLIENT

    client, app = service
    data = await create(client)
    host = await attach(client, data, "host")
    assert not app[PENDING]  # Authenticated sockets do not count.
    waiting = [await client.ws_connect("/ws") for _ in range(PENDING_PER_CLIENT)]
    assert (await client.get("/ws")).status == 429
    for ws in waiting:
        await ws.close()
    await asyncio.sleep(0.05)
    assert not app[PENDING]
    await host.close()


async def test_relay_credentials_only_after_approval(service):
    client, app = service
    config = app[CONFIG]
    config.turn_urls, config.turn_secret = ("turns:turn.example.org",), "s" * 40
    data = await create(client)
    ws = await client.ws_connect("/ws")
    await ws.send_json({"room": data["room"], "role": "host", "token": data["token"]})
    assert "credential" not in (await ws.receive(timeout=2)).data
    response = await client.post(
        "/api/join",
        json={"room": data["room"], "invitation": data["invitation"], "name": "G"},
    )
    guest = await client.ws_connect("/ws")
    await guest.send_json(
        {"room": data["room"], "role": "guest", "token": (await response.json())["token"]}
    )
    assert "credential" not in (await guest.receive(timeout=2)).data
    assert (await ws.receive_json(timeout=2))["type"] == "waiting"
    await ws.send_json({"type": "approve"})
    for peer, role in ((ws, "host"), (guest, "guest")):
        message = await peer.receive_json(timeout=2)
        assert message["type"] == "approved"
        assert message["ice"]["iceTransportPolicy"] == "relay"
        assert message["ice"]["iceServers"][0]["username"].endswith(role)
    await ws.close()
    await guest.close()


@pytest.mark.parametrize(
    "body, kind",
    [
        ("[" * 8000, "application/json"),
        ("{}", "application/json; charset=bogus"),
        ("[]", "application/json"),
    ],
)
async def test_malformed_requests_are_client_errors(service, body, kind):
    client, _ = service
    response = await client.post(
        "/api/join", data=body, headers={"Content-Type": kind}
    )
    assert response.status == 400


@pytest.mark.parametrize(
    "create_key, turn_secret",
    [
        (KEY, "REPLACE_WITH_A_DIFFERENT_RANDOM_SECRET"),
        ("REPLACE_WITH_" + "x" * 32, "s" * 40),
        (KEY, KEY),
    ],
)
async def test_example_or_shared_secrets_rejected(create_key, turn_secret):
    config = Config(
        "https://calls.example.org",
        create_key,
        turn_urls=("turns:turn.example.org",),
        turn_secret=turn_secret,
    )
    with pytest.raises(ValueError):
        config.validate()
