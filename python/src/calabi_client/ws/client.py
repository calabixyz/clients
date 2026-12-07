"""A connection to the WebSocket feed."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable
from types import TracebackType
from typing import Any, Self

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosedOK

from calabi_client.chain import MAINNET_WS_URL
from calabi_client.ws.protocol import (
    ClientMessage,
    Ping,
    ServerMessage,
    Subscribe,
    Subscription,
    Unsubscribe,
    decode_server_message,
    encode_client_message,
)

#: The largest message accepted, as in the Rust client. An account snapshot
#: with many open orders is large.
MAX_MESSAGE_BYTES = 64 * 1024 * 1024


class WsClient:
    """A connection to the WebSocket feed.

    The connection answers the server's pings on its own while it is read.
    Read it continuously: the server closes a connection that does not read a
    frame within 15 seconds.

    ```python
    async with await WsClient.connect() as ws:
        await ws.subscribe([L2BookSubscription(market_id=1, nlevels=5)])
        async for message in ws:
            ...
    ```
    """

    def __init__(self, connection: ClientConnection) -> None:
        self._connection = connection
        self._next_id = 1

    @classmethod
    async def connect(cls, url: str = MAINNET_WS_URL, **options: Any) -> WsClient:
        """`options` go to `websockets.asyncio.client.connect`."""
        options.setdefault("max_size", MAX_MESSAGE_BYTES)
        return cls(await connect(url, **options))

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    async def subscribe(self, subscriptions: Iterable[Subscription]) -> int:
        """Returns the request id the `Subscribed` acknowledgement echoes."""
        request_id = self._take_id()
        await self.send(Subscribe(id=request_id, subscription=list(subscriptions)))
        return request_id

    async def unsubscribe(self, subscriptions: Iterable[Subscription]) -> int:
        """Returns the request id the `Unsubscribed` acknowledgement echoes."""
        request_id = self._take_id()
        await self.send(Unsubscribe(id=request_id, subscription=list(subscriptions)))
        return request_id

    async def ping(self) -> None:
        """An application-level ping. The server answers with `Pong`."""
        await self.send(Ping())

    async def send(self, message: ClientMessage) -> None:
        await self._connection.send(encode_client_message(message))

    async def recv(self) -> ServerMessage:
        """The next message from the server. Raises
        `websockets.exceptions.ConnectionClosed` once the connection is closed."""
        while True:
            raw = await self._connection.recv()
            # The server sends text only.
            if isinstance(raw, str):
                return decode_server_message(raw)

    def __aiter__(self) -> AsyncIterator[ServerMessage]:
        return self._messages()

    async def _messages(self) -> AsyncIterator[ServerMessage]:
        """Every message until the server closes the connection normally."""
        try:
            while True:
                yield await self.recv()
        except ConnectionClosedOK:
            return

    async def close(self) -> None:
        await self._connection.close()

    def _take_id(self) -> int:
        request_id = self._next_id
        self._next_id += 1
        return request_id
