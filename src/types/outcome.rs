use alloy_primitives::{Address, B256};
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use super::{AssetId, MarginMode, MarketId, OrderId, OrderRemovalReason, OrderSide, OrderStatus};
use crate::{ApiError, Error, ErrorDetails, ExchangeErrorView};

/// The final outcome of a transaction, as the submit and lookup routes answer
/// it. The API never answers "pending".
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "status", content = "details", rename_all = "camelCase")]
pub enum TransactionOutcome {
    /// Executed and committed. Soft rejections (a post-only order that would
    /// cross, a cancel of an unknown order) are inside the result.
    Ok(CommittedTransaction),
    /// Committed, but the payload failed. The nonce is used.
    Failed(FailedTransaction),
    /// Nothing happened: refused, discarded, expired, or no outcome by the
    /// deadline (`transactionNotIncluded`). The nonce is not used.
    Err(ErrorDetails),
}

impl TransactionOutcome {
    pub fn into_result(self) -> Result<CommittedTransaction, Error> {
        match self {
            Self::Ok(committed) => Ok(committed),
            Self::Failed(failed) => Err(Error::Failed(Box::new(failed))),
            Self::Err(details) => Err(Error::Api(Box::new(ApiError {
                status: None,
                retry_after: None,
                details,
            }))),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CommittedTransaction {
    pub hash: B256,
    pub account: Option<Address>,
    pub nonce: Option<u64>,
    /// `None` for payloads with nothing to report, such as
    /// `claimReferralRewards`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub result: Option<ExecutionResult>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FailedTransaction {
    pub hash: B256,
    pub account: Option<Address>,
    pub nonce: Option<u64>,
    pub error: ErrorDetails,
}

/// What a committed transaction did, tagged by payload.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", rename_all_fields = "camelCase")]
#[non_exhaustive]
pub enum ExecutionResult {
    PlaceOrder(PlaceOrderResult),
    ModifyOrderSize(ModifyResultView),
    CancelOrders(CancelOrdersResultView),
    CancelByCloid(CancelByCloidResultView),
    SetLeverage {
        market_id: MarketId,
        leverage: Decimal,
    },
    SetMarginMode {
        market_id: MarketId,
        margin_mode: MarginMode,
    },
    CreateSubaccount {
        /// 1 to 7.
        number: u8,
        address: Address,
    },
    RequestWithdrawal {
        asset_id: AssetId,
        /// The total debit.
        amount: Decimal,
        fee: Decimal,
        /// What the bridge pays out on Arbitrum.
        net_amount: Decimal,
    },
    Transfer {
        from: Address,
        to: Address,
        asset_id: AssetId,
        amount: Decimal,
    },
    VaultDeposit {
        amount: Decimal,
        shares_minted: Decimal,
        nav_per_share: Decimal,
    },
    VaultRequestWithdraw {
        withdrawal_id: u64,
        shares: Decimal,
        /// Block time from which the withdrawal can be completed.
        mature_time: u64,
    },
    VaultCompleteWithdraw {
        withdrawal_id: u64,
        owner: Address,
        shares_burned: Decimal,
        amount: Decimal,
        nav_per_share: Decimal,
    },
    RegisterTradingKey {
        owner: Address,
        trading_key: Address,
        name: String,
    },
    RevokeTradingKey {
        owner: Address,
        trading_key: Address,
    },
    RenameTradingKey {
        owner: Address,
        trading_key: Address,
        name: String,
    },
    SetPositionTpSl(PositionTpSlResult),
    PlaceBracketOrder(BracketOrderResult),
    AdjustIsolatedMargin {
        market_id: MarketId,
        amount: Decimal,
        /// The collateral after the change.
        isolated_margin: Decimal,
    },
    /// The order waits for the taker delay and the wait for its result ran
    /// out. It runs in the first block at or after `release_at_ms`, and cannot
    /// be cancelled.
    TakerQueued {
        seq: u64,
        release_at_ms: u64,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PlaceOrderResult {
    /// One entry per order, in the payload's order.
    pub orders: Vec<OrderResult>,
}

/// One placed order, aggregated over its fills in this transaction.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OrderResult {
    pub order_id: OrderId,
    pub client_order_id: Option<u64>,
    pub market_id: MarketId,
    pub side: OrderSide,
    pub order_status: OrderStatus,
    /// Set when the order was cancelled or rejected.
    pub reason: Option<OrderRemovalReason>,
    pub requested_size: Decimal,
    /// The accepted size, after the reduce-only clamp.
    pub size: Decimal,
    pub filled_size: Decimal,
    pub resting_size: Decimal,
    pub average_price: Option<Decimal>,
    pub fee: Decimal,
    pub realized_pnl: Decimal,
    pub fill_count: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum ModifyStatus {
    Modified,
    Rejected,
}

/// The order fields are `None` when the order is unknown or not the caller's.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ModifyResultView {
    pub order_id: OrderId,
    pub modify_status: ModifyStatus,
    pub error: Option<ExchangeErrorView>,
    pub client_order_id: Option<u64>,
    pub market_id: Option<MarketId>,
    pub side: Option<OrderSide>,
    pub previous_remaining_size: Option<Decimal>,
    pub remaining_size: Option<Decimal>,
    /// Margin reserved (positive) or released (negative).
    pub margin_delta: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum CancelOrdersResultView {
    /// One entry per order id, in the payload's order.
    Orders(Vec<CancelResultView>),
    /// The answer to a cancel-all.
    All(CancelAllResultView),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum CancelStatus {
    Cancelled,
    Rejected,
}

/// The order fields are `None` when the order is unknown or not the caller's.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CancelResultView {
    pub order_id: OrderId,
    pub cancel_status: CancelStatus,
    pub error: Option<ExchangeErrorView>,
    pub client_order_id: Option<u64>,
    pub market_id: Option<MarketId>,
    pub side: Option<OrderSide>,
    pub cancelled_size: Decimal,
    pub released_margin: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CancelAllResultView {
    pub cancelled_order_ids: Vec<OrderId>,
    pub failed: Vec<CancelFailureView>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CancelFailureView {
    pub order_id: OrderId,
    pub error: ExchangeErrorView,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CancelByCloidResultView {
    /// One entry per client order id, in the payload's order.
    pub orders: Vec<CloidCancelResultView>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CloidCancelResultView {
    pub client_order_id: u64,
    /// The order that held the id. `None` when no open order holds it.
    pub order_id: Option<OrderId>,
    pub cancel_status: CancelStatus,
    pub error: Option<ExchangeErrorView>,
    pub market_id: Option<MarketId>,
    pub side: Option<OrderSide>,
    pub cancelled_size: Decimal,
    pub released_margin: Decimal,
}

/// The position's legs after the change.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PositionTpSlResult {
    pub market_id: MarketId,
    pub take_profit: Option<OrderId>,
    pub stop_loss: Option<OrderId>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BracketOrderResult {
    pub order: OrderResult,
    pub take_profit: Option<OrderId>,
    pub stop_loss: Option<OrderId>,
}
