"""The messages of the WebSocket feed (`/ws`)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any

import msgspec

from calabi_client.errors import ExchangeErrorView
from calabi_client.model import Model
from calabi_client.types.account import AccountState, OrderView
from calabi_client.types.common import (
    CandleResolution,
    MarginMode,
    OrderRemovalReason,
    TierLevel,
)
from calabi_client.types.history import FillView, LedgerEntryView
from calabi_client.types.market import (
    CandleBar,
    CandleSnapshot,
    L2Book,
    MarketsResponse,
    MarketState,
)
from calabi_client.types.outcome import CancelFailureView
from calabi_client.values import address

#: The book depth of an `l2Book` subscription without `nlevels`.
DEFAULT_BOOK_LEVELS = 10


# ─── Topics ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class Topic:
    """A topic name, such as `l2Book::1::5` or `account::0x...`."""

    kind: str
    """`markets`, `market`, `l2Book`, `candle` or `account`."""
    market_id: int | None = None
    nlevels: int | None = None
    resolution: CandleResolution | None = None
    address: str | None = None

    def __str__(self) -> str:
        if self.kind == "markets":
            return "markets"
        if self.kind == "market":
            return f"market::{self.market_id}"
        if self.kind == "l2Book":
            return f"l2Book::{self.market_id}::{self.nlevels}"
        if self.kind == "candle":
            assert self.resolution is not None
            return f"candle::{self.market_id}::{self.resolution.value}"
        return f"account::{self.address}"

    @classmethod
    def parse(cls, text: str) -> Topic:
        parts = text.split("::")
        try:
            if parts == ["markets"]:
                return cls(kind="markets")
            if parts[0] == "market" and len(parts) == 2:
                return cls(kind="market", market_id=int(parts[1]))
            if parts[0] == "l2Book" and len(parts) == 3:
                return cls(kind="l2Book", market_id=int(parts[1]), nlevels=int(parts[2]))
            if parts[0] == "candle" and len(parts) == 3:
                return cls(
                    kind="candle",
                    market_id=int(parts[1]),
                    resolution=CandleResolution(parts[2]),
                )
            if parts[0] == "account" and len(parts) == 2:
                return cls(kind="account", address=address(parts[1]))
        except ValueError:
            pass
        raise ValueError(f"unknown topic {text!r}")


# ─── Subscriptions ───────────────────────────────────────────────────────────


class MarketsSubscription(Model, tag_field="type", tag="markets"):
    """Every market's state. Live frames hold the markets that changed."""

    def topic(self) -> Topic:
        return Topic(kind="markets")


class MarketSubscription(Model, tag_field="type", tag="market"):
    market_id: int

    def topic(self) -> Topic:
        return Topic(kind="market", market_id=self.market_id)


class L2BookSubscription(Model, tag_field="type", tag="l2Book"):
    """The top `nlevels` levels (1 to 10, default 10) of a book. Every frame is
    the whole top of the book."""

    market_id: int
    nlevels: int | None = None

    def topic(self) -> Topic:
        nlevels = DEFAULT_BOOK_LEVELS if self.nlevels is None else self.nlevels
        return Topic(kind="l2Book", market_id=self.market_id, nlevels=nlevels)


class CandleSubscription(Model, tag_field="type", tag="candle"):
    market_id: int
    resolution: CandleResolution

    def topic(self) -> Topic:
        return Topic(kind="candle", market_id=self.market_id, resolution=self.resolution)


class AccountSubscription(Model, tag_field="type", tag="account"):
    """One account's changes. Only for an account that may trade."""

    address: str

    def __post_init__(self) -> None:
        address(self.address)

    def topic(self) -> Topic:
        return Topic(kind="account", address=address(self.address))


Subscription = (
    MarketsSubscription
    | MarketSubscription
    | L2BookSubscription
    | CandleSubscription
    | AccountSubscription
)


# ─── Client messages ─────────────────────────────────────────────────────────


class Subscribe(Model, tag_field="method", tag="subscribe"):
    """Answered with a `subscriptionError` per refused entry, then
    `subscribed`, then one snapshot per accepted topic."""

    id: int | None
    """Echoed in the acknowledgement."""
    subscription: list[Subscription]


class Unsubscribe(Model, tag_field="method", tag="unsubscribe"):
    id: int | None
    subscription: list[Subscription]


class Ping(Model, tag_field="method", tag="ping"):
    """An application-level ping, answered with `Pong`."""


ClientMessage = Subscribe | Unsubscribe | Ping


# ─── Account frames ──────────────────────────────────────────────────────────


class OrderUpdateStatus(StrEnum):
    RESTING = "resting"
    PARTIALLY_FILLED = "partiallyFilled"
    MODIFIED = "modified"
    """The size was changed."""
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    TRIGGER_PENDING = "triggerPending"
    """Parked until its trigger price."""
    TRIGGERED = "triggered"
    """A parked order fired. Its fills and its next update follow in the same
    block."""


class PositionUpdateReason(StrEnum):
    FILL = "fill"
    FUNDING_SETTLEMENT = "fundingSettlement"
    LIQUIDATION = "liquidation"
    ADL = "adl"
    VAULT_TAKEOVER = "vaultTakeover"
    ISOLATED_MARGIN_CHANGE = "isolatedMarginChange"
    """The collateral of an isolated position changed and its size did not."""


class AdlCounterpartyKind(StrEnum):
    USER = "user"
    """A winning account, deleveraged at the mark."""
    VAULT = "vault"
    """The vault's backstop, taking over at the bankruptcy price."""


class AccountStateFrame(AccountState, tag_field="type", tag="accountState"):
    """The snapshot of the account topic."""


class OrderUpdate(Model, tag_field="type", tag="orderUpdate"):
    """One step of an order's life. An order gets exactly one terminal update
    (`filled`, `cancelled` or `rejected`), and it is its last frame."""

    status: OrderUpdateStatus
    reason: OrderRemovalReason | None
    """Set for `cancelled` and `rejected`."""
    order: OrderView
    """The order after this step."""


class FillUpdate(FillView, tag_field="type", tag="fill"):
    """A fill of one of the account's orders. Partial fills of a resting order
    arrive as fills, not as order updates."""

    remaining_size: Decimal
    """The order's remaining size after this fill."""
    balance_after: Decimal
    """The wallet balance (cross) or the isolated margin after the fill."""


class MarginUpdate(LedgerEntryView, tag_field="type", tag="marginUpdate"):
    """A balance movement other than trading and funding."""


class PositionUpdate(Model, tag_field="type", tag="positionUpdate"):
    market_id: int
    size: Decimal
    """Signed. `0` once closed."""
    entry_price: Decimal
    realized_pnl: Decimal
    """Since the position opened. A full close starts a new record, so the
    closing frame reads `0`: the close itself is in the deltas."""
    realized_funding: Decimal
    isolated_margin: Decimal | None
    margin_mode: MarginMode
    reason: PositionUpdateReason
    realized_pnl_delta: Decimal
    realized_funding_delta: Decimal
    balance_after: Decimal


class FundingSettled(Model, tag_field="type", tag="fundingSettled"):
    market_id: int
    funding_rate: Decimal
    oracle_price: Decimal
    position_size: Decimal
    payment: Decimal
    """Positive when received, negative when paid."""
    balance_after: Decimal


class LeverageChanged(Model, tag_field="type", tag="leverageChanged"):
    market_id: int
    leverage: Decimal


class MarginModeChanged(Model, tag_field="type", tag="marginModeChanged"):
    market_id: int
    margin_mode: MarginMode


class FeeTier(Model, tag_field="type", tag="feeTier"):
    """The account moved to another fee tier."""

    tier_level: TierLevel
    volume_14d: Decimal = msgspec.field(name="volume14d")
    maker_fee_rate: Decimal
    taker_fee_rate: Decimal


class CancelRejected(Model, tag_field="type", tag="cancelRejected"):
    order_id: int
    error: ExchangeErrorView


class ModifyRejected(Model, tag_field="type", tag="modifyRejected"):
    order_id: int
    error: ExchangeErrorView


class CancelAllRejected(Model, tag_field="type", tag="cancelAllRejected"):
    """The orders a cancel-all could not cancel."""

    failures: list[CancelFailureView]


class LiquidationBatch(Model, tag_field="type", tag="liquidationBatch"):
    """One liquidation order run against the account. Its fills come first."""

    scope: int | None
    """The margin group: `None` for the cross pool, else the isolated
    position's market."""
    market_id: int
    aggressive: bool
    """Whether the whole group was closed out rather than reduced."""
    target_size: Decimal
    filled_size: Decimal
    average_price: Decimal
    realized_pnl: Decimal
    cancelled_orders: int
    equity_after: Decimal
    maintenance_margin_after: Decimal


class PositionAdl(Model, tag_field="type", tag="positionAdl"):
    """A slice of a bankrupt position moved by auto-deleveraging."""

    bankrupt_account: str
    counterparty_account: str
    scope: int | None
    market_id: int
    size: Decimal
    price: Decimal
    bankruptcy_deficit: Decimal
    counterparty_kind: AdlCounterpartyKind


#: The `data` of an `account` topic frame. The snapshot is `AccountStateFrame`;
#: the frames after it are the account's changes, in ledger order.
AccountFrame = (
    AccountStateFrame
    | OrderUpdate
    | FillUpdate
    | MarginUpdate
    | PositionUpdate
    | FundingSettled
    | LeverageChanged
    | MarginModeChanged
    | FeeTier
    | CancelRejected
    | ModifyRejected
    | CancelAllRejected
    | LiquidationBatch
    | PositionAdl
)

#: The `data` of a `stream` message, typed by its topic. `CandleSnapshot` is
#: the snapshot of a `candle` topic, `CandleBar` a live frame of it.
StreamData = MarketsResponse | MarketState | L2Book | CandleSnapshot | CandleBar | AccountFrame


# ─── Server messages ─────────────────────────────────────────────────────────


class Connected(Model, tag_field="type", tag="connected"):
    """The first message of every connection."""


class Subscribed(Model, tag_field="type", tag="subscribed"):
    """Answers every `subscribe` with the topics it accepted."""

    id: int | None
    topics: list[str]


class Unsubscribed(Model, tag_field="type", tag="unsubscribed"):
    """Answers an `unsubscribe`. With `id` `None`, follows the
    `subscriptionError` of a subscription the server ended."""

    id: int | None
    topics: list[str]


class Stream(Model, tag_field="type", tag="stream"):
    """A snapshot or a live update of a topic, in ledger order."""

    topic: str
    data: Any
    """A `StreamData` value, typed by the topic."""


class Pong(Model, tag_field="type", tag="pong"):
    pass


class ErrorMessage(Model, tag_field="type", tag="error"):
    """A request failed. The connection stays open."""

    code: str
    message: str
    data: Any


class SubscriptionError(Model, tag_field="type", tag="subscriptionError"):
    """A subscription entry was refused, or the server ended a subscription.
    `topic` is `None` when the entry did not parse."""

    code: str
    message: str
    data: Any
    topic: str | None


class Resync(Model, tag_field="type", tag="resync"):
    """Frames of the topic were lost. A fresh snapshot follows: replace the
    topic's state with it."""

    topic: str


ServerMessage = (
    Connected
    | Subscribed
    | Unsubscribed
    | Stream
    | Pong
    | ErrorMessage
    | SubscriptionError
    | Resync
)


class _RawStream(Model, tag_field="type", tag="stream"):
    topic: str
    data: msgspec.Raw


_RawServerMessage = (
    Connected
    | Subscribed
    | Unsubscribed
    | _RawStream
    | Pong
    | ErrorMessage
    | SubscriptionError
    | Resync
)

_DECODER = msgspec.json.Decoder(_RawServerMessage)


def stream_data(topic: Topic, data: Any) -> StreamData:
    """Types the `data` of a stream message by its topic."""
    if topic.kind == "markets":
        return msgspec.convert(data, MarketsResponse)
    if topic.kind == "market":
        return msgspec.convert(data, MarketState)
    if topic.kind == "l2Book":
        return msgspec.convert(data, L2Book)
    if topic.kind == "candle":
        if isinstance(data, dict) and "candles" in data:
            return msgspec.convert(data, CandleSnapshot)
        return msgspec.convert(data, CandleBar)
    result: StreamData = msgspec.convert(data, AccountFrame)
    return result


def decode_server_message(text: str | bytes) -> ServerMessage:
    """One message from the server, with a stream's `data` typed by its topic."""
    message = _DECODER.decode(text)
    if isinstance(message, _RawStream):
        data = msgspec.json.decode(message.data)
        return Stream(topic=message.topic, data=stream_data(Topic.parse(message.topic), data))
    return message


def encode_client_message(message: ClientMessage) -> str:
    return msgspec.json.encode(message).decode()
