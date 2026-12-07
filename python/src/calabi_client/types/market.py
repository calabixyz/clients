from __future__ import annotations

from decimal import Decimal

import msgspec

from calabi_client.model import Model
from calabi_client.types.common import (
    CandleResolution,
    MarginMode,
    MarketStatus,
    MarketType,
    TierLevel,
)
from calabi_client.types.referral import RefereeDiscount


class ApiVersionResponse(Model):
    """`GET /v1/version`."""

    api_version: int
    """Goes up by one with every change a client can detect. Gate a feature on
    the version it shipped in."""


class MarketConfig(Model):
    market_id: int
    symbol: str
    """`BASE/QUOTE`, for example `BTC/USDC`."""
    market_type: MarketType
    status: MarketStatus
    tick_size: Decimal
    lot_size: Decimal
    min_order_size: Decimal
    max_order_notional: Decimal
    """Largest USDC notional of one order that is not reduce-only."""
    max_leverage: Decimal
    margin_mode: MarginMode
    """`cross` allows cross and isolated positions, `isolated` only isolated."""
    max_slippage: Decimal
    """Largest distance of a market order's worst price from the mark."""
    impact_notional: Decimal


class FeeTierView(Model):
    level: TierLevel
    min_volume_14d: Decimal = msgspec.field(name="minVolume14d")
    maker_fee_rate: Decimal
    """Negative for a rebate."""
    taker_fee_rate: Decimal


class AssetInfo(Model):
    asset_id: int
    symbol: str
    denomination: str
    usd_price: Decimal
    """Approximate, for display only."""


class MetaResponse(Model):
    """`GET /v1/meta`: every market, the fee tiers and the assets."""

    markets: list[MarketConfig]
    fee_tiers: list[FeeTierView]
    assets: list[AssetInfo]

    def market(self, market_id: int) -> MarketConfig | None:
        return next((m for m in self.markets if m.market_id == market_id), None)

    def market_by_symbol(self, symbol: str) -> MarketConfig | None:
        """The market of `BASE/QUOTE`, for example `BTC/USDC`."""
        return next((m for m in self.markets if m.symbol == symbol), None)


class MarketState(Model):
    """The live state of a market."""

    market_id: int
    status: MarketStatus
    mark_price: Decimal
    oracle_price: Decimal
    mid_price: Decimal | None
    """`None` unless both sides of the book have orders."""
    best_bid: Decimal | None
    best_ask: Decimal | None
    last_trade_price: Decimal | None
    open_interest: Decimal
    """Both sides together, in base units."""
    open_interest_notional: Decimal
    # The 24-hour statistics are `None` until the server's history has caught
    # up with the chain once since it started.
    volume_24h: Decimal | None = msgspec.field(name="volume24h")
    quote_volume_24h: Decimal | None = msgspec.field(name="quoteVolume24h")
    trades_24h: int | None = msgspec.field(name="trades24h")
    open_24h: Decimal | None = msgspec.field(name="open24h")
    high_24h: Decimal | None = msgspec.field(name="high24h")
    low_24h: Decimal | None = msgspec.field(name="low24h")
    price_change_24h: Decimal | None = msgspec.field(name="priceChange24h")
    price_change_percent_24h: Decimal | None = msgspec.field(name="priceChangePercent24h")
    funding_rate: Decimal
    """Hourly rate of the last settlement."""
    predicted_funding_rate: Decimal
    last_funding_time: int | None
    next_funding_time: int | None
    oracle_stale: bool


class MarketsResponse(Model):
    """`GET /v1/markets`, and the `markets` topic. A live frame holds only the
    markets that changed."""

    markets: list[MarketState]


class L2Level(Model):
    price: Decimal
    size: Decimal
    order_count: int


class L2Book(Model):
    """The top of a book, aggregated by price. Best price first on each side."""

    market_id: int
    nlevels: int
    bids: list[L2Level]
    asks: list[L2Level]


class CandleBar(Model):
    """A mark-price candle. `volume` and `trade_count` come from trades."""

    open_time: int
    close_time: int
    """The bar's last millisecond."""
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    trade_count: int


class CandlesResponse(Model):
    """`GET /v1/markets/{marketId}/candles`, oldest first."""

    market_id: int
    resolution: CandleResolution
    candles: list[CandleBar]


class CandleSnapshot(Model):
    """The snapshot of a `candle` topic, oldest first."""

    candles: list[CandleBar]


class AccountFees(Model):
    """The fee tier an account trades at."""

    address: str
    tier_level: TierLevel
    volume_14d: Decimal = msgspec.field(name="volume14d")
    maker_fee_rate: Decimal
    taker_fee_rate: Decimal
    referee_discount: RefereeDiscount | None


class FeesResponse(Model):
    """`GET /v1/fees`."""

    fee_tiers: list[FeeTierView]
    account: AccountFees | None
    """Set when the request named an address."""
