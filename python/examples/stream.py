"""Streams the BTC/USDC book and, with `CALABI_ACCOUNT` set, an account.

```sh
uv run examples/stream.py
```
"""

import asyncio
import os

from calabi_client.types import L2Book
from calabi_client.ws import (
    AccountStateFrame,
    AccountSubscription,
    FillUpdate,
    L2BookSubscription,
    Resync,
    Stream,
    Subscription,
    SubscriptionError,
    WsClient,
)

BTC_USDC = 0


async def main() -> None:
    subscriptions: list[Subscription] = [L2BookSubscription(market_id=BTC_USDC, nlevels=5)]
    if account := os.environ.get("CALABI_ACCOUNT"):
        subscriptions.append(AccountSubscription(address=account))

    async with await WsClient.connect() as ws:
        await ws.subscribe(subscriptions)
        async for message in ws:
            match message:
                case Stream(data=L2Book(bids=bids, asks=asks)):
                    best_bid = bids[0].price if bids else None
                    best_ask = asks[0].price if asks else None
                    print(f"book: {best_bid} / {best_ask}")
                case Stream(data=AccountStateFrame() as state):
                    print(f"account: equity {state.summary.account_equity}")
                case Stream(data=FillUpdate() as fill):
                    print(f"fill: {fill.size} @ {fill.price}")
                case Stream(data=frame):
                    print(f"account: {frame}")
                case SubscriptionError(topic=topic, code=code, message=text):
                    print(f"{topic}: {code} ({text})")
                case Resync(topic=topic):
                    print(f"{topic}: resync, a snapshot follows")


if __name__ == "__main__":
    asyncio.run(main())
