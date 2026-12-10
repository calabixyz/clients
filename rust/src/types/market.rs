use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use super::{AssetId, CandleResolution, MarginMode, MarketId, MarketStatus, MarketType, TierLevel};

/// `GET /v1/meta`: every market, the fee tiers and the assets.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MetaResponse {
    pub markets: Vec<MarketConfig>,
    pub fee_tiers: Vec<FeeTierView>,
    pub assets: Vec<AssetInfo>,
}

impl MetaResponse {
    pub fn market(&self, market_id: MarketId) -> Option<&MarketConfig> {
        self.markets.iter().find(|market| market.market_id == market_id)
    }

    /// The market of `BASE/QUOTE`, for example `BTC/USDC`.
    pub fn market_by_symbol(&self, symbol: &str) -> Option<&MarketConfig> {
        self.markets.iter().find(|market| market.symbol == symbol)
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MarketConfig {
    pub market_id: MarketId,
    /// `BASE/QUOTE`, for example `BTC/USDC`.
    pub symbol: String,
    pub market_type: MarketType,
    pub status: MarketStatus,
    pub tick_size: Decimal,
    pub lot_size: Decimal,
    pub min_order_size: Decimal,
    /// Largest USDC notional of one order that is not reduce-only.
    pub max_order_notional: Decimal,
    pub max_leverage: Decimal,
    /// `cross` allows cross and isolated positions, `isolated` only isolated.
    pub margin_mode: MarginMode,
    /// Largest distance of a market order's worst price from the mark.
    pub max_slippage: Decimal,
    pub impact_notional: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FeeTierView {
    pub level: TierLevel,
    pub min_volume_14d: Decimal,
    /// Negative for a rebate.
    pub maker_fee_rate: Decimal,
    pub taker_fee_rate: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AssetInfo {
    pub asset_id: AssetId,
    pub symbol: String,
    pub denomination: String,
    /// Approximate, for display only.
    pub usd_price: Decimal,
}

/// `GET /v1/markets`, and the `markets` topic. A live frame holds only the
/// markets that changed.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MarketsResponse {
    pub markets: Vec<MarketState>,
}

/// The live state of a market.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MarketState {
    pub market_id: MarketId,
    pub status: MarketStatus,
    pub mark_price: Decimal,
    pub oracle_price: Decimal,
    /// `None` unless both sides of the book have orders.
    pub mid_price: Option<Decimal>,
    pub best_bid: Option<Decimal>,
    pub best_ask: Option<Decimal>,
    pub last_trade_price: Option<Decimal>,
    /// Both sides together, in base units.
    pub open_interest: Decimal,
    pub open_interest_notional: Decimal,
    // The 24-hour statistics are `None` until the server's history has
    // caught up with the chain once since it started.
    pub volume_24h: Option<Decimal>,
    pub quote_volume_24h: Option<Decimal>,
    pub trades_24h: Option<u64>,
    pub open_24h: Option<Decimal>,
    pub high_24h: Option<Decimal>,
    pub low_24h: Option<Decimal>,
    pub price_change_24h: Option<Decimal>,
    pub price_change_percent_24h: Option<Decimal>,
    /// Hourly rate of the last settlement.
    pub funding_rate: Decimal,
    pub predicted_funding_rate: Decimal,
    pub last_funding_time: Option<u64>,
    pub next_funding_time: Option<u64>,
    pub oracle_stale: bool,
}

/// The top of a book, aggregated by price. Best price first on each side.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct L2Book {
    pub market_id: MarketId,
    pub nlevels: u8,
    pub bids: Vec<L2Level>,
    pub asks: Vec<L2Level>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct L2Level {
    pub price: Decimal,
    pub size: Decimal,
    pub order_count: u32,
}

/// `GET /v1/markets/:marketId/candles`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CandlesResponse {
    pub market_id: MarketId,
    pub resolution: CandleResolution,
    /// Oldest first.
    pub candles: Vec<CandleBar>,
}

/// A mark-price candle. `volume` and `trade_count` come from the market's
/// trades.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CandleBar {
    pub open_time: u64,
    /// The bar's last millisecond.
    pub close_time: u64,
    pub open: Decimal,
    pub high: Decimal,
    pub low: Decimal,
    pub close: Decimal,
    pub volume: Decimal,
    pub trade_count: u64,
}

/// The snapshot of a `candle` topic, oldest first.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CandleSnapshot {
    pub candles: Vec<CandleBar>,
}

/// `GET /v1/fees`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FeesResponse {
    pub fee_tiers: Vec<FeeTierView>,
    /// Set when the request named an address.
    pub account: Option<AccountFees>,
}

/// The fee tier an account trades at.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AccountFees {
    pub address: Address,
    pub tier_level: TierLevel,
    pub volume_14d: Decimal,
    pub maker_fee_rate: Decimal,
    pub taker_fee_rate: Decimal,
    pub referee_discount: Option<RefereeDiscount>,
}

/// A referred wallet's fee discount. While `volume_used` is below
/// `volume_cap`, a positive fee is `rate` lower.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RefereeDiscount {
    pub rate: Decimal,
    pub volume_cap: Decimal,
    pub volume_used: Decimal,
}
