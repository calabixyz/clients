"""Read-only checks against mainnet. They send no transaction.

```sh
CALABI_LIVE=1 uv run pytest -m live
```

Set `CALABI_REST_URL` and `CALABI_WS_URL` to check another fullnode.
"""

import asyncio
import os

import pytest

from calabi_client import (
    API_VERSION,
    MAINNET_REST_URL,
    MAINNET_WS_URL,
    ApiError,
    CandlesQuery,
    ErrorCode,
    HistoryQuery,
    RestClient,
)
from calabi_client.types import CandleResolution, LedgerEntryKind, PortfolioRange, StrategyKind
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


async def active_account(client: RestClient) -> str:
    """The protocol vault's market making account: it always has orders and
    fills."""
    vault = await client.vault()
    return next(s.address for s in vault.strategies if s.strategy is StrategyKind.MARKET_MAKING)


def test_rest_reads_decode() -> None:
    async def run() -> None:
        async with rest() as client:
            await client.healthy()
            assert await client.api_version() == API_VERSION, (
                "the server runs another API version: update the package"
            )

            meta = await client.meta()
            market_id = meta.markets[0].market_id
            await client.markets()
            await client.market(market_id)
            await client.l2_book(market_id, 5)
            await client.candles(market_id, CandlesQuery(resolution=CandleResolution.ONE_HOUR))
            await client.referral_config()

            account = await active_account(client)
            page = HistoryQuery(limit=50)
            await client.fees(account)
            await client.account(account)
            await client.whitelisted(account)
            await client.nonces(account)
            await client.orders(account, page)
            await client.fills(account, page)
            await client.funding(account, page)
            await client.history(account, page)
            await client.portfolio(account, PortfolioRange.ONE_DAY)
            await client.referral(account)
            await client.referees(account, page)
            await client.vault_account(account)
            await client.leaderboard()

            kinds = [LedgerEntryKind.VAULT_ALLOCATION_IN, LedgerEntryKind.VAULT_ALLOCATION_OUT]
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
            with pytest.raises(ApiError) as transaction:
                await client.transaction("0x" + "11" * 32)
            assert transaction.value.code == ErrorCode.TRANSACTION_NOT_FOUND

    asyncio.run(run())


def test_websocket_snapshots_decode() -> None:
    async def run() -> None:
        async with rest() as client:
            account = await active_account(client)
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
