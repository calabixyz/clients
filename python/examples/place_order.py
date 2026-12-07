"""Places a post-only bid 5% under the best bid of BTC/USDC, then cancels it.

```sh
CALABI_PRIVATE_KEY=0x… uv run examples/place_order.py
```

The key may be the account's own key or one of its trading keys. With a
trading key, set `CALABI_ACCOUNT` to the account it signs for.
"""

import asyncio
import os
from decimal import ROUND_DOWN, Decimal

from eth_account import Account

from calabi_client import ChainId, RestClient, Transaction
from calabi_client.tx import CancelOrders, OrderRequest, PlaceOrder
from calabi_client.types import OrderSide, PlaceOrderResult


def round_to(price: Decimal, tick: Decimal) -> Decimal:
    """Rounds `price` down to a multiple of `tick`."""
    return (price / tick).to_integral_value(ROUND_DOWN) * tick


async def main() -> None:
    signer = Account.from_key(os.environ["CALABI_PRIVATE_KEY"])
    account = os.environ.get("CALABI_ACCOUNT", signer.address)

    async with RestClient() as client:
        meta = await client.meta()
        market = meta.market_by_symbol("BTC/USDC")
        if market is None:
            raise SystemExit("BTC/USDC is not listed")
        book = await client.l2_book(market.market_id, 1)
        if not book.bids:
            raise SystemExit("the book has no bids")

        price = round_to(book.bids[0].price * Decimal("0.95"), market.tick_size)
        order = OrderRequest.limit(
            market.market_id, OrderSide.BUY, market.min_order_size, price
        ).post_only()
        placed = await client.submit(
            Transaction.new(account, PlaceOrder.single(order), ChainId.MAINNET).sign(signer)
        )
        assert isinstance(placed.result, PlaceOrderResult)
        result = placed.result.orders[0]
        print(f"order {result.order_id} is {result.order_status} at {price}")

        cancelled = await client.submit(
            Transaction.new(account, CancelOrders.ids([result.order_id]), ChainId.MAINNET).sign(
                signer
            )
        )
        print(f"cancel: {cancelled.result}")


if __name__ == "__main__":
    asyncio.run(main())
