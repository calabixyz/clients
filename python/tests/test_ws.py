"""`WsClient` against a local WebSocket server that replays the fixtures."""

import asyncio
import json
from typing import Any

import pytest
from helpers import fixture, fixture_bytes
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosedError

from calabi_client.types import L2Book
from calabi_client.ws import (
    AccountSubscription,
    Connected,
    L2BookSubscription,
    MarketsSubscription,
    Pong,
    Resync,
    ServerMessage,
    Stream,
    Subscribed,
    Unsubscribed,
    WsClient,
)

ACCOUNT = "0x276c57e99bc2cc04ebb73d055a489cec1b5859e6"


async def replay(connection: ServerConnection) -> None:
    """Connected, then one answer per client message. A binary frame comes
    before the stream: the client skips it."""
    await connection.send(fixture_bytes("ws_server_connected").decode())
    async for raw in connection:
        request = json.loads(raw)
        method = request["method"]
        if method == "subscribe":
            topics = [_topic(entry) for entry in request["subscription"]]
            await connection.send(
                json.dumps({"type": "subscribed", "id": request["id"], "topics": topics})
            )
            await connection.send(b"\x00binary")
            await connection.send(fixture_bytes("ws_stream_l2_book").decode())
        elif method == "unsubscribe":
            topics = [_topic(entry) for entry in request["subscription"]]
            await connection.send(
                json.dumps({"type": "unsubscribed", "id": request["id"], "topics": topics})
            )
        elif method == "ping":
            await connection.send(json.dumps({"type": "pong"}))


def _topic(entry: dict[str, Any]) -> str:
    if entry["type"] == "l2Book":
        return f"l2Book::{entry['marketId']}::{entry['nlevels'] or 10}"
    if entry["type"] == "account":
        return f"account::{entry['address']}"
    return str(entry["type"])


async def with_server(test: Any) -> Any:
    async with serve(replay, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        return await test(f"ws://127.0.0.1:{port}")


def test_subscribe_stream_and_ping() -> None:
    async def run(url: str) -> list[ServerMessage]:
        async with await WsClient.connect(url) as ws:
            received = [await ws.recv()]
            first = await ws.subscribe(
                [L2BookSubscription(market_id=1, nlevels=5), AccountSubscription(address=ACCOUNT)]
            )
            received += [await ws.recv(), await ws.recv()]
            await ws.ping()
            received.append(await ws.recv())
            second = await ws.unsubscribe([MarketsSubscription()])
            received.append(await ws.recv())
            assert (first, second) == (1, 2)
            return received

    connected, subscribed, stream, pong, unsubscribed = asyncio.run(with_server(run))
    assert isinstance(connected, Connected)
    assert isinstance(subscribed, Subscribed)
    assert subscribed.id == 1
    assert subscribed.topics == ["l2Book::1::5", f"account::{ACCOUNT}"]
    assert isinstance(stream, Stream)
    assert isinstance(stream.data, L2Book)
    assert stream.topic == fixture("ws_stream_l2_book")["topic"]
    assert isinstance(pong, Pong)
    assert isinstance(unsubscribed, Unsubscribed)
    assert unsubscribed.id == 2


async def one_message_then_close(code: int) -> list[ServerMessage]:
    """The server sends `connected`, then closes with `code`."""

    async def handler(connection: ServerConnection) -> None:
        await connection.send(fixture_bytes("ws_server_connected").decode())
        await connection.close(code=code)

    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with await WsClient.connect(f"ws://127.0.0.1:{port}") as ws:
            return [message async for message in ws]


def test_iteration_ends_when_the_server_closes_normally() -> None:
    messages = asyncio.run(one_message_then_close(1000))
    assert len(messages) == 1
    assert isinstance(messages[0], Connected)


def test_an_abnormal_close_raises() -> None:
    with pytest.raises(ConnectionClosedError):
        asyncio.run(one_message_then_close(1011))


def test_large_messages_are_accepted() -> None:
    """An account snapshot can exceed the 1 MiB default of `websockets`."""
    topic = "x" * (2 * 1024 * 1024)

    async def handler(connection: ServerConnection) -> None:
        await connection.send(json.dumps({"type": "resync", "topic": topic}))
        await connection.close()

    async def run() -> ServerMessage:
        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with await WsClient.connect(f"ws://127.0.0.1:{port}") as ws:
                return await ws.recv()

    message = asyncio.run(run())
    assert isinstance(message, Resync)
    assert message.topic == topic
