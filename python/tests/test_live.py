"""Read-only checks against mainnet. They send no transaction.

```sh
CALABI_LIVE=1 uv run pytest -m live
```

Set `CALABI_REST_URL` and `CALABI_WS_URL` to check another fullnode, and
`CALABI_ACCOUNT` to read another account.
"""

import asyncio
import os

import pytest

from calabi_client import (
    MAINNET_REST_URL,
    MAINNET_WS_URL,
    ApiError,
    CandlesQuery,
    ErrorCode,
    HistoryQuery,
    RestClient,
)
from calabi_client.types import CandleResolution, LedgerEntryKind
from calabi_client.ws import (
    AccountSubscription,
    CandleSubscription,
    L2BookSubscription,
    MarketsSubscription,
    MarketSubscription,
    Stream,
    SubscriptionError,
    WsClient,
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("CALABI_LIVE") != "1", reason="reads mainnet"),
]


def rest() -> RestClient:
    return RestClient(os.environ.get("CALABI_REST_URL", MAINNET_REST_URL))


def active_account() -> str:
    """An account with orders and fills."""
    return os.environ.get("CALABI_ACCOUNT", "0x276c57e99bc2cc04ebb73d055a489cec1b5859e6")


def test_rest_reads_decode() -> None:
    async def run() -> None:
        async with rest() as client:
            await client.healthy()

            meta = await client.meta()
            market_id = meta.markets[0].market_id
            await client.markets()
            await client.market(market_id)
            await client.l2_book(market_id, 5)
            await client.candles(market_id, CandlesQuery(resolution=CandleResolution.ONE_HOUR))

            account = active_account()
            page = HistoryQuery(limit=50)
            await client.fees(account)
            await client.account(account)
            await client.nonces(account)
            await client.orders(account, page)
            await client.fills(account, page)
            await client.funding(account, page)
            await client.history(account, page)

            kinds = [LedgerEntryKind.DEPOSIT, LedgerEntryKind.WITHDRAWAL]
            first = await client.history(account, page, kinds)
            assert all(entry.kind in kinds for entry in first.history)
            if first.next_cursor is not None:
                await client.history(account, page.page(first.next_cursor), kinds)

    asyncio.run(run())


def test_errors_carry_the_api_code() -> None:
    async def run() -> None:
        async with rest() as client:
            with pytest.raises(ApiError) as market:
                await client.market(2**64 - 1)
            assert market.value.code == ErrorCode.MARKET_NOT_FOUND

    asyncio.run(run())


def test_websocket_snapshots_decode() -> None:
    async def run() -> None:
        account = active_account()
        url = os.environ.get("CALABI_WS_URL", MAINNET_WS_URL)
        async with await WsClient.connect(url) as ws:
            await ws.subscribe(
                [
                    MarketsSubscription(),
                    MarketSubscription(market_id=1),
                    L2BookSubscription(market_id=1),
                    CandleSubscription(market_id=1, resolution=CandleResolution.ONE_MINUTE),
                    AccountSubscription(address=account),
                ]
            )
            snapshots = 0
            async for message in ws:
                if isinstance(message, SubscriptionError):
                    pytest.fail(f"{message.topic}: {message.code} {message.message}")
                if isinstance(message, Stream):
                    snapshots += 1
                    if snapshots == 5:
                        return

    asyncio.run(asyncio.wait_for(run(), timeout=20))
