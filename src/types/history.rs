use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use super::{
    AssetId, FillDirection, FillLiquidity, LedgerEntryKind, MarketId, OrderId, OrderRemovalReason, OrderSide,
    OrderView, PortfolioRange, TradeId,
};

// Every list is newest first. Pass `next_cursor` back as the cursor of the
// next page; `None` means there is none.

/// `GET /v1/accounts/:address/orders`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OrdersResponse {
    pub orders: Vec<OrderHistoryEntry>,
    pub next_cursor: Option<String>,
}

/// An order as it stands after its last update.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OrderHistoryEntry {
    #[serde(flatten)]
    pub order: OrderView,
    pub average_price: Option<Decimal>,
    /// Why the order closed. `None` while open and when filled.
    pub reason: Option<OrderRemovalReason>,
    /// Block time of the last update.
    pub block_time: u64,
}

/// `GET /v1/accounts/:address/fills`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FillsResponse {
    pub fills: Vec<FillView>,
    pub next_cursor: Option<String>,
}

/// The account's leg of a trade.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FillView {
    /// Shared by the maker and the taker leg.
    pub trade_id: TradeId,
    pub order_id: OrderId,
    pub client_order_id: Option<u64>,
    pub market_id: MarketId,
    pub side: OrderSide,
    pub liquidity: FillLiquidity,
    pub price: Decimal,
    pub size: Decimal,
    /// Negative for a maker rebate.
    pub fee: Decimal,
    pub realized_pnl: Decimal,
    /// Positive when received.
    pub realized_funding: Decimal,
    pub reduce_only: bool,
    /// Whether the liquidation engine placed this leg's order.
    pub liquidation: bool,
    pub block_time: u64,
    /// The signed position before the fill. `None` when unknown.
    pub start_position: Option<Decimal>,
    pub start_entry_price: Option<Decimal>,
    pub direction: Option<FillDirection>,
}

/// `GET /v1/accounts/:address/funding`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FundingResponse {
    pub funding: Vec<FundingPaymentView>,
    pub next_cursor: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FundingPaymentView {
    pub market_id: MarketId,
    /// The rate this settlement charged.
    pub funding_rate: Decimal,
    pub oracle_price: Decimal,
    pub position_size: Decimal,
    /// Positive when received, negative when paid.
    pub payment: Decimal,
    pub block_time: u64,
}

/// `GET /v1/accounts/:address/history`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LedgerResponse {
    pub history: Vec<LedgerEntryView>,
    pub next_cursor: Option<String>,
}

/// A balance movement other than trading and funding. Also the
/// `marginUpdate` frame of the account topic.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LedgerEntryView {
    pub kind: LedgerEntryKind,
    pub asset_id: AssetId,
    /// The signed change of the balance. For `adl` and `vaultTakeover`, the
    /// notional of the slice that moved.
    pub amount: Decimal,
    pub fee: Option<Decimal>,
    pub net_amount: Option<Decimal>,
    pub counterparty: Option<Address>,
    pub market_id: Option<MarketId>,
    pub size: Option<Decimal>,
    pub price: Option<Decimal>,
    pub block_time: u64,
}

/// `GET /v1/accounts/:address/portfolio`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PortfolioResponse {
    pub range: PortfolioRange,
    pub start_time: Option<u64>,
    pub summary: PortfolioSummary,
    pub points: Vec<PortfolioPoint>,
}

/// The change of the account's running totals over the range.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PortfolioSummary {
    pub account_equity: Decimal,
    pub start_equity: Decimal,
    pub net_flows: Decimal,
    pub pnl: Decimal,
    pub volume: Decimal,
    pub fees: Decimal,
    pub funding: Decimal,
    pub max_drawdown: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PortfolioPoint {
    pub time: u64,
    pub account_equity: Decimal,
    pub pnl: Decimal,
}
