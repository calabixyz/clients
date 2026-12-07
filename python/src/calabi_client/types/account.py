from __future__ import annotations

from decimal import Decimal

import msgspec

from calabi_client.model import Model
from calabi_client.types.common import (
    AccountHealthStatus,
    MarginMode,
    OrderKind,
    OrderSide,
    OrderStatus,
    TimeInForce,
    TriggerOrigin,
)


class MarginSummary(Model):
    account_equity: Decimal
    """`collateral + unrealized_pnl + unsettled funding`."""
    collateral: Decimal
    unrealized_pnl: Decimal
    total_notional: Decimal
    initial_margin: Decimal
    """Initial margin of the positions."""
    order_margin: Decimal
    """Margin reserved by open orders."""
    maintenance_margin: Decimal
    available_to_trade: Decimal
    withdrawable: Decimal
    """The most a withdrawal, transfer or vault deposit can take now."""
    margin_ratio: Decimal | None
    """`maintenance_margin / account_equity`. `None` without equity."""
    health_status: AccountHealthStatus


class BalanceView(Model):
    asset_id: int
    symbol: str
    balance: Decimal


class PositionLeverage(Model):
    margin_mode: MarginMode = msgspec.field(name="type")
    value: Decimal


class PositionFunding(Model):
    since_open: Decimal
    """Settled since the position opened. Positive when received."""
    unsettled: Decimal


class PositionView(Model):
    market_id: int
    size: Decimal
    """Positive for a long, negative for a short."""
    entry_price: Decimal
    mark_price: Decimal
    position_value: Decimal
    unrealized_pnl: Decimal
    return_on_equity: Decimal
    realized_pnl: Decimal
    """Trading PnL realized since the position opened, without funding or fees."""
    liquidation_price: Decimal | None
    initial_margin: Decimal
    maintenance_margin: Decimal
    margin_used: Decimal
    leverage: PositionLeverage
    isolated_margin: Decimal | None
    """The collateral of an isolated position. `None` for a cross position."""
    funding: PositionFunding


class OrderView(Model):
    """An order, as open orders, order history and `orderUpdate` frames show it."""

    order_id: int
    client_order_id: int | None
    market_id: int
    side: OrderSide
    order_type: OrderKind
    price: Decimal | None
    """The limit price of a limit order, or of a trigger order with a limit
    execution."""
    max_slippage: Decimal | None
    """The slippage bound of a market order, or of a trigger order with a market
    execution."""
    trigger_price: Decimal | None
    trigger_origin: TriggerOrigin | None
    entry_order_id: int | None
    """The entry order of a bracket leg."""
    size: Decimal
    filled_size: Decimal
    remaining_size: Decimal
    time_in_force: TimeInForce
    reduce_only: bool
    status: OrderStatus
    placed_time: int
    updated_time: int


class MarketSetting(Model):
    market_id: int
    margin_mode: MarginMode
    leverage: Decimal | None
    """`None` when only the margin mode was set."""


class TradingKeyView(Model):
    address: str
    name: str
    """A display label only."""


class AccountState(Model):
    """`GET /v1/accounts/{address}`, and the snapshot of an `account` topic.

    An address with no account yet has a state too: `exists` is false and the
    lists are empty.
    """

    address: str
    exists: bool
    owner: str | None
    """The master address that owns the account. `None` without an account."""
    whitelisted: bool
    """Whether the account may trade."""
    summary: MarginSummary
    """The whole account: the cross pool and every isolated position."""
    cross_summary: MarginSummary
    """The cross pool only."""
    balances: list[BalanceView]
    positions: list[PositionView]
    open_orders: list[OrderView]
    market_settings: list[MarketSetting]
    trading_keys: list[TradingKeyView]
    """Keys allowed to sign for the account's owner. A subaccount lists its
    owner's keys."""
    subaccounts: list[str]
    """Empty when the account is itself a subaccount."""

    def position(self, market_id: int) -> PositionView | None:
        return next((p for p in self.positions if p.market_id == market_id), None)


class WhitelistStatus(Model):
    """`GET /v1/accounts/{address}/whitelisted`."""

    address: str
    whitelisted: bool
    """Whether the account may trade: whitelisted, or joined with a code."""


class SignerNonces(Model):
    """`GET /v1/accounts/{signer}/nonces`. Nonces are per signer, not per account."""

    signer: str
    highest_nonce: int | None
    """`None` until the signer has a committed transaction."""
