use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use super::{
    AccountHealthStatus, AssetId, MarginMode, MarketId, OrderId, OrderKind, OrderSide, OrderStatus, TimeInForce,
    TriggerOrigin,
};

/// `GET /v1/accounts/:address`, and the snapshot of an `account` topic.
///
/// An address with no account yet has a state too: `exists` is `false` and
/// the lists are empty.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AccountState {
    pub address: Address,
    pub exists: bool,
    /// The master address that owns the account. `None` without an account.
    pub owner: Option<Address>,
    /// Whether the account may trade.
    pub whitelisted: bool,
    /// The whole account: the cross pool and every isolated position.
    pub summary: MarginSummary,
    /// The cross pool only.
    pub cross_summary: MarginSummary,
    /// Free balance per asset.
    pub balances: Vec<BalanceView>,
    pub positions: Vec<PositionView>,
    pub open_orders: Vec<OrderView>,
    /// Markets where the account set a leverage or a margin mode.
    pub market_settings: Vec<MarketSetting>,
    /// Keys allowed to sign for the account's owner. A subaccount lists its
    /// owner's keys.
    pub trading_keys: Vec<TradingKeyView>,
    /// Empty when the account is itself a subaccount.
    pub subaccounts: Vec<Address>,
}

impl AccountState {
    pub fn position(&self, market_id: MarketId) -> Option<&PositionView> {
        self.positions.iter().find(|position| position.market_id == market_id)
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MarginSummary {
    /// `collateral + unrealized_pnl + unsettled funding`.
    pub account_equity: Decimal,
    pub collateral: Decimal,
    pub unrealized_pnl: Decimal,
    pub total_notional: Decimal,
    /// Initial margin of the positions.
    pub initial_margin: Decimal,
    /// Margin reserved by open orders.
    pub order_margin: Decimal,
    pub maintenance_margin: Decimal,
    pub available_to_trade: Decimal,
    /// The most a withdrawal, transfer or vault deposit can take now.
    pub withdrawable: Decimal,
    /// `maintenance_margin / account_equity`. `None` without equity.
    pub margin_ratio: Option<Decimal>,
    pub health_status: AccountHealthStatus,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BalanceView {
    pub asset_id: AssetId,
    pub symbol: String,
    pub balance: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PositionView {
    pub market_id: MarketId,
    /// Positive for a long, negative for a short.
    pub size: Decimal,
    pub entry_price: Decimal,
    pub mark_price: Decimal,
    pub position_value: Decimal,
    pub unrealized_pnl: Decimal,
    pub return_on_equity: Decimal,
    /// Trading PnL realized since the position opened, without funding or fees.
    pub realized_pnl: Decimal,
    pub liquidation_price: Option<Decimal>,
    pub initial_margin: Decimal,
    pub maintenance_margin: Decimal,
    pub margin_used: Decimal,
    pub leverage: PositionLeverage,
    /// The collateral of an isolated position. `None` for a cross position.
    pub isolated_margin: Option<Decimal>,
    pub funding: PositionFunding,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PositionLeverage {
    #[serde(rename = "type")]
    pub margin_mode: MarginMode,
    pub value: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PositionFunding {
    /// Settled since the position opened. Positive when received.
    pub since_open: Decimal,
    pub unsettled: Decimal,
}

/// An order, as open orders, order history and `orderUpdate` frames show it.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OrderView {
    pub order_id: OrderId,
    pub client_order_id: Option<u64>,
    pub market_id: MarketId,
    pub side: OrderSide,
    pub order_type: OrderKind,
    /// The limit price of a limit order, or of a trigger order with a limit
    /// execution.
    pub price: Option<Decimal>,
    /// The slippage bound of a market order, or of a trigger order with a
    /// market execution.
    pub max_slippage: Option<Decimal>,
    pub trigger_price: Option<Decimal>,
    pub trigger_origin: Option<TriggerOrigin>,
    /// The entry order of a bracket leg.
    pub entry_order_id: Option<OrderId>,
    pub size: Decimal,
    pub filled_size: Decimal,
    pub remaining_size: Decimal,
    pub time_in_force: TimeInForce,
    pub reduce_only: bool,
    pub status: OrderStatus,
    pub placed_time: u64,
    pub updated_time: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MarketSetting {
    pub market_id: MarketId,
    pub margin_mode: MarginMode,
    /// `None` when only the margin mode was set.
    pub leverage: Option<Decimal>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TradingKeyView {
    pub address: Address,
    /// A display label only.
    pub name: String,
}

/// `GET /v1/accounts/:address/whitelisted`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct WhitelistStatus {
    pub address: Address,
    /// Whether the account may trade: whitelisted, or joined with a code.
    pub whitelisted: bool,
}

/// `GET /v1/accounts/:signer/nonces`. Nonces are per signer, not per account.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SignerNonces {
    pub signer: Address,
    /// `None` until the signer has a committed transaction.
    pub highest_nonce: Option<u64>,
}
