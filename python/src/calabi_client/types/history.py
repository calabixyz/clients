"""History lists. Every list is newest first. Pass `next_cursor` back as the
cursor of the next page; `None` means there is none."""

from __future__ import annotations

from decimal import Decimal

from calabi_client.model import Model
from calabi_client.types.account import OrderView
from calabi_client.types.common import (
    FillDirection,
    FillLiquidity,
    LedgerEntryKind,
    OrderRemovalReason,
    OrderSide,
    PortfolioRange,
)


class OrderHistoryEntry(OrderView):
    """An order as it stands after its last update."""

    average_price: Decimal | None
    reason: OrderRemovalReason | None
    """Why the order closed. `None` while open and when filled."""
    block_time: int
    """Block time of the last update."""


class OrdersResponse(Model):
    """`GET /v1/accounts/{address}/orders`."""

    orders: list[OrderHistoryEntry]
    next_cursor: str | None


class FillView(Model):
    """The account's leg of a trade."""

    trade_id: int
    """Shared by the maker and the taker leg."""
    order_id: int
    client_order_id: int | None
    market_id: int
    side: OrderSide
    liquidity: FillLiquidity
    price: Decimal
    size: Decimal
    fee: Decimal
    """Negative for a maker rebate."""
    realized_pnl: Decimal
    realized_funding: Decimal
    """Positive when received."""
    reduce_only: bool
    liquidation: bool
    """Whether the liquidation engine placed this leg's order."""
    block_time: int
    start_position: Decimal | None
    """The signed position before the fill. `None` when unknown."""
    start_entry_price: Decimal | None
    direction: FillDirection | None


class FillsResponse(Model):
    """`GET /v1/accounts/{address}/fills`."""

    fills: list[FillView]
    next_cursor: str | None


class FundingPaymentView(Model):
    market_id: int
    funding_rate: Decimal
    """The rate this settlement charged."""
    oracle_price: Decimal
    position_size: Decimal
    payment: Decimal
    """Positive when received, negative when paid."""
    block_time: int


class FundingResponse(Model):
    """`GET /v1/accounts/{address}/funding`."""

    funding: list[FundingPaymentView]
    next_cursor: str | None


class LedgerEntryView(Model):
    """A balance movement other than trading and funding. Also the
    `marginUpdate` frame of the account topic."""

    kind: LedgerEntryKind
    asset_id: int
    amount: Decimal
    """The signed change of the balance. For `adl` and `vaultTakeover`, the
    notional of the slice that moved."""
    fee: Decimal | None
    net_amount: Decimal | None
    counterparty: str | None
    market_id: int | None
    size: Decimal | None
    price: Decimal | None
    block_time: int


class LedgerResponse(Model):
    """`GET /v1/accounts/{address}/history`."""

    history: list[LedgerEntryView]
    next_cursor: str | None


class PortfolioSummary(Model):
    """The change of the account's running totals over the range."""

    account_equity: Decimal
    start_equity: Decimal
    net_flows: Decimal
    pnl: Decimal
    volume: Decimal
    fees: Decimal
    funding: Decimal
    max_drawdown: Decimal


class PortfolioPoint(Model):
    time: int
    account_equity: Decimal
    pnl: Decimal


class PortfolioResponse(Model):
    """`GET /v1/accounts/{address}/portfolio`."""

    range: PortfolioRange
    start_time: int | None
    summary: PortfolioSummary
    points: list[PortfolioPoint]
