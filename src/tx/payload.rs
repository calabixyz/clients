//! The payloads a user signs.
//!
//! BCS encodes structs field by field and enums by variant index, so the field
//! order of every struct and the variant order of every enum here are part of
//! the signed bytes. They match the chain's types and must not change.

use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use crate::{
    serde_util,
    types::{AssetId, MarginMode, MarketId, OrderId, OrderSide, TimeInForce, USDC},
};

/// A transaction payload, tagged by its camelCase name: `{"placeOrder": {…}}`.
///
/// The variant order is the BCS variant index (`PlaceOrder` is 0,
/// `ClaimReferralRewards` is 20). Payloads that need a role on the chain are
/// not part of this crate.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum Payload {
    PlaceOrder(PlaceOrder),
    ModifyOrderSize(ModifyOrderSize),
    CancelOrders(CancelOrders),
    CancelByCloid(CancelByCloid),
    SetPositionTpSl(SetPositionTpSl),
    PlaceBracketOrder(PlaceBracketOrder),
    AdjustIsolatedMargin(AdjustIsolatedMargin),
    SetLeverage(SetLeverage),
    SetMarginMode(SetMarginMode),
    CreateSubaccount(CreateSubaccount),
    Transfer(Transfer),
    RequestWithdrawal(RequestWithdrawal),
    RegisterTradingKey(RegisterTradingKey),
    RevokeTradingKey(RevokeTradingKey),
    RenameTradingKey(RenameTradingKey),
    BindReferrer(BindReferrer),
    VaultDeposit(VaultDeposit),
    VaultRequestWithdraw(VaultRequestWithdraw),
    VaultCompleteWithdraw(VaultCompleteWithdraw),
    SetReferralCode(SetReferralCode),
    ClaimReferralRewards(ClaimReferralRewards),
}

/// How a payload is signed.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum SigningScheme {
    /// `personal_sign` of `keccak256("Calabi::SigningTransaction") ‖ BCS`.
    Eip191,
    /// Typed data a wallet can display.
    Eip712,
}

impl Payload {
    /// The JSON tag, for example `placeOrder`.
    pub fn kind(&self) -> &'static str {
        match self {
            Self::PlaceOrder(_) => "placeOrder",
            Self::ModifyOrderSize(_) => "modifyOrderSize",
            Self::CancelOrders(_) => "cancelOrders",
            Self::CancelByCloid(_) => "cancelByCloid",
            Self::SetPositionTpSl(_) => "setPositionTpSl",
            Self::PlaceBracketOrder(_) => "placeBracketOrder",
            Self::AdjustIsolatedMargin(_) => "adjustIsolatedMargin",
            Self::SetLeverage(_) => "setLeverage",
            Self::SetMarginMode(_) => "setMarginMode",
            Self::CreateSubaccount(_) => "createSubaccount",
            Self::Transfer(_) => "transfer",
            Self::RequestWithdrawal(_) => "requestWithdrawal",
            Self::RegisterTradingKey(_) => "registerTradingKey",
            Self::RevokeTradingKey(_) => "revokeTradingKey",
            Self::RenameTradingKey(_) => "renameTradingKey",
            Self::BindReferrer(_) => "bindReferrer",
            Self::VaultDeposit(_) => "vaultDeposit",
            Self::VaultRequestWithdraw(_) => "vaultRequestWithdraw",
            Self::VaultCompleteWithdraw(_) => "vaultCompleteWithdraw",
            Self::SetReferralCode(_) => "setReferralCode",
            Self::ClaimReferralRewards(_) => "claimReferralRewards",
        }
    }

    pub fn signing_scheme(&self) -> SigningScheme {
        match self {
            Self::Transfer(_)
            | Self::RequestWithdrawal(_)
            | Self::RegisterTradingKey(_)
            | Self::RevokeTradingKey(_)
            | Self::RenameTradingKey(_)
            | Self::BindReferrer(_)
            | Self::ClaimReferralRewards(_) => SigningScheme::Eip712,
            _ => SigningScheme::Eip191,
        }
    }
}

macro_rules! impl_into_payload {
    ($($variant:ident),+ $(,)?) => {
        $(impl From<$variant> for Payload {
            fn from(payload: $variant) -> Self {
                Self::$variant(payload)
            }
        })+
    };
}

impl_into_payload!(
    PlaceOrder,
    ModifyOrderSize,
    CancelOrders,
    CancelByCloid,
    SetPositionTpSl,
    PlaceBracketOrder,
    AdjustIsolatedMargin,
    SetLeverage,
    SetMarginMode,
    CreateSubaccount,
    Transfer,
    RequestWithdrawal,
    RegisterTradingKey,
    RevokeTradingKey,
    RenameTradingKey,
    BindReferrer,
    VaultDeposit,
    VaultRequestWithdraw,
    VaultCompleteWithdraw,
    SetReferralCode,
    ClaimReferralRewards,
);

// Decimals are strings in JSON and in BCS. The chain signs the string as sent,
// so `"0.5"` and `"0.50"` are different payloads; `Decimal` keeps the scale it
// was built with.

// ─── Orders ──────────────────────────────────────────────────────────────────

/// Places 1 to 50 orders, in list order. The transaction is atomic: a hard
/// failure of one order fails all of them.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct PlaceOrder {
    pub orders: Vec<OrderRequest>,
}

impl PlaceOrder {
    pub fn single(order: OrderRequest) -> Self {
        Self { orders: vec![order] }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct OrderRequest {
    pub market_id: MarketId,
    pub side: OrderSide,
    /// Base units: a multiple of the lot size, at least the minimum size.
    #[serde(with = "rust_decimal::serde::str")]
    pub size: Decimal,
    pub order_type: OrderType,
    /// Must be `ioc` for a market order, and for a trigger order with a
    /// market execution.
    pub time_in_force: TimeInForce,
    pub reduce_only: bool,
    /// At most `2^53 - 1`, unique among the account's open orders.
    pub client_order_id: Option<u64>,
}

impl OrderRequest {
    /// A good-til-cancelled limit order.
    pub fn limit(market_id: MarketId, side: OrderSide, size: Decimal, price: Decimal) -> Self {
        Self::new(
            market_id,
            side,
            size,
            OrderType::Limit { price },
            TimeInForce::GoodTilCancelled,
        )
    }

    /// A market order: fills at once within `max_slippage` (a fraction, `0.01`
    /// is 1%) of the mark price.
    pub fn market(market_id: MarketId, side: OrderSide, size: Decimal, max_slippage: Decimal) -> Self {
        Self::new(
            market_id,
            side,
            size,
            OrderType::Market { max_slippage },
            TimeInForce::ImmediateOrCancel,
        )
    }

    /// Waits off the book until the mark moves against the position: a buy
    /// fires at or above the trigger price, a sell at or below it.
    pub fn stop_loss(market_id: MarketId, side: OrderSide, size: Decimal, trigger: Trigger) -> Self {
        Self::new(
            market_id,
            side,
            size,
            OrderType::StopLoss(trigger),
            trigger.time_in_force(),
        )
    }

    /// Waits off the book until the mark moves in favour of the position: a
    /// buy fires at or below the trigger price, a sell at or above it.
    pub fn take_profit(market_id: MarketId, side: OrderSide, size: Decimal, trigger: Trigger) -> Self {
        Self::new(
            market_id,
            side,
            size,
            OrderType::TakeProfit(trigger),
            trigger.time_in_force(),
        )
    }

    fn new(
        market_id: MarketId,
        side: OrderSide,
        size: Decimal,
        order_type: OrderType,
        time_in_force: TimeInForce,
    ) -> Self {
        Self {
            market_id,
            side,
            size,
            order_type,
            time_in_force,
            reduce_only: false,
            client_order_id: None,
        }
    }

    pub fn time_in_force(mut self, time_in_force: TimeInForce) -> Self {
        self.time_in_force = time_in_force;
        self
    }

    pub fn post_only(self) -> Self {
        self.time_in_force(TimeInForce::PostOnly)
    }

    pub fn ioc(self) -> Self {
        self.time_in_force(TimeInForce::ImmediateOrCancel)
    }

    pub fn reduce_only(mut self) -> Self {
        self.reduce_only = true;
        self
    }

    pub fn client_order_id(mut self, client_order_id: u64) -> Self {
        self.client_order_id = Some(client_order_id);
        self
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", rename_all_fields = "camelCase", deny_unknown_fields)]
pub enum OrderType {
    Market {
        #[serde(with = "rust_decimal::serde::str")]
        max_slippage: Decimal,
    },
    Limit {
        #[serde(with = "rust_decimal::serde::str")]
        price: Decimal,
    },
    StopLoss(Trigger),
    TakeProfit(Trigger),
}

/// A stop-loss or take-profit: the mark price that fires it, and the order it
/// becomes.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Trigger {
    #[serde(with = "rust_decimal::serde::str")]
    pub trigger_price: Decimal,
    pub execution: TriggerExecution,
}

impl Trigger {
    /// Fires as a market order within `max_slippage` of the mark.
    pub fn market(trigger_price: Decimal, max_slippage: Decimal) -> Self {
        Self {
            trigger_price,
            execution: TriggerExecution::Market { max_slippage },
        }
    }

    /// Fires as a limit order at `price`.
    pub fn limit(trigger_price: Decimal, price: Decimal) -> Self {
        Self {
            trigger_price,
            execution: TriggerExecution::Limit { price },
        }
    }

    fn time_in_force(self) -> TimeInForce {
        match self.execution {
            TriggerExecution::Market { .. } => TimeInForce::ImmediateOrCancel,
            TriggerExecution::Limit { .. } => TimeInForce::GoodTilCancelled,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", rename_all_fields = "camelCase", deny_unknown_fields)]
pub enum TriggerExecution {
    Market {
        #[serde(with = "rust_decimal::serde::str")]
        max_slippage: Decimal,
    },
    Limit {
        #[serde(with = "rust_decimal::serde::str")]
        price: Decimal,
    },
}

/// Sets the remaining size of a resting order. A larger size moves the order
/// to the back of its price level.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct ModifyOrderSize {
    pub order_id: OrderId,
    #[serde(with = "rust_decimal::serde::str")]
    pub size: Decimal,
}

/// Cancels 1 to 50 orders by id, or every open order of the account.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct CancelOrders {
    /// Empty with `cancel_all`.
    pub order_ids: Vec<OrderId>,
    pub cancel_all: bool,
    /// With `cancel_all`, limits it to one market. Must be `None` otherwise.
    pub market_id: Option<MarketId>,
}

impl CancelOrders {
    pub fn ids(order_ids: impl IntoIterator<Item = OrderId>) -> Self {
        Self {
            order_ids: order_ids.into_iter().collect(),
            cancel_all: false,
            market_id: None,
        }
    }

    /// Every open order, trigger orders included; `market_id` limits it to
    /// one market.
    pub fn all(market_id: Option<MarketId>) -> Self {
        Self {
            order_ids: Vec::new(),
            cancel_all: true,
            market_id,
        }
    }
}

/// Cancels the account's open orders that hold these client order ids.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct CancelByCloid {
    pub client_order_ids: Vec<u64>,
}

/// The legs the position on one market should have. A `None` leg is
/// cancelled if it exists; sending the same legs again changes nothing.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SetPositionTpSl {
    pub market_id: MarketId,
    pub take_profit: Option<Trigger>,
    pub stop_loss: Option<Trigger>,
}

/// An entry order with a take-profit and/or a stop-loss that arm on its first
/// fill.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct PlaceBracketOrder {
    /// A market or limit order that is not reduce-only.
    pub order: OrderRequest,
    pub take_profit: Option<Trigger>,
    pub stop_loss: Option<Trigger>,
}

// ─── Margin and account settings ─────────────────────────────────────────────
//
// The payloads that carry an `account` must name the envelope account.

/// Adds collateral to an isolated position (positive `amount`) or removes it
/// (negative).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct AdjustIsolatedMargin {
    #[serde(with = "serde_util::address")]
    pub account: Address,
    pub market_id: MarketId,
    #[serde(with = "rust_decimal::serde::str")]
    pub amount: Decimal,
}

/// Refused while the account has open orders on the market.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SetLeverage {
    #[serde(with = "serde_util::address")]
    pub account: Address,
    pub market_id: MarketId,
    #[serde(with = "rust_decimal::serde::str")]
    pub leverage: Decimal,
}

/// Refused while the account has a position or a resting order on the market.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SetMarginMode {
    #[serde(with = "serde_util::address")]
    pub account: Address,
    pub market_id: MarketId,
    pub margin_mode: MarginMode,
}

/// Creates the owner's next subaccount (1 to 7). `account` is the master
/// address.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct CreateSubaccount {
    #[serde(with = "serde_util::address")]
    pub account: Address,
}

// ─── Funds (EIP-712) ─────────────────────────────────────────────────────────

/// Default `signature_chain_id` of the EIP-712 payloads. `0` names no network.
///
/// `signature_chain_id` is the `chainId` of the EIP-712 domain. A wallet sets
/// it to the network it is connected to. The exchange only uses it to check
/// the signature: it selects no network and moves no funds on one. A key that
/// signs without a wallet can keep this value.
pub const DEFAULT_SIGNATURE_CHAIN_ID: u64 = 0;

/// Moves USDC between two exchange accounts of the same owner, such as the
/// master account and a subaccount. `from` must be the envelope account.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Transfer {
    #[serde(with = "serde_util::address")]
    pub from: Address,
    #[serde(with = "serde_util::address")]
    pub to: Address,
    pub asset_id: AssetId,
    #[serde(with = "rust_decimal::serde::str")]
    pub amount: Decimal,
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl Transfer {
    pub fn usdc(from: Address, to: Address, amount: Decimal) -> Self {
        Self {
            from,
            to,
            asset_id: USDC,
            amount,
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

/// Withdraws USDC from the envelope account. The bridge pays it out to the
/// same address on Arbitrum.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct RequestWithdrawal {
    pub asset_id: AssetId,
    /// The total debit, bridge fee included. At most 6 decimal places.
    #[serde(with = "rust_decimal::serde::str")]
    pub amount: Decimal,
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl RequestWithdrawal {
    pub fn usdc(amount: Decimal) -> Self {
        Self {
            asset_id: USDC,
            amount,
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

// ─── Trading keys (EIP-712, signed by the owner itself) ──────────────────────
//
// `account` is the owner's master address, and the envelope account must be
// the signer. A trading key cannot manage keys.

/// Lets `trading_key` sign for every account of the owner.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct RegisterTradingKey {
    #[serde(with = "serde_util::address")]
    pub account: Address,
    #[serde(with = "serde_util::address")]
    pub trading_key: Address,
    /// A display label, at most 32 bytes.
    pub name: String,
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl RegisterTradingKey {
    pub fn new(account: Address, trading_key: Address, name: impl Into<String>) -> Self {
        Self {
            account,
            trading_key,
            name: name.into(),
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct RevokeTradingKey {
    #[serde(with = "serde_util::address")]
    pub account: Address,
    #[serde(with = "serde_util::address")]
    pub trading_key: Address,
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl RevokeTradingKey {
    pub fn new(account: Address, trading_key: Address) -> Self {
        Self {
            account,
            trading_key,
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct RenameTradingKey {
    #[serde(with = "serde_util::address")]
    pub account: Address,
    #[serde(with = "serde_util::address")]
    pub trading_key: Address,
    pub name: String,
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl RenameTradingKey {
    pub fn new(account: Address, trading_key: Address, name: impl Into<String>) -> Self {
        Self {
            account,
            trading_key,
            name: name.into(),
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

// ─── Referral ────────────────────────────────────────────────────────────────

/// Binds the signing wallet to a referrer, for life. EIP-712, signed by the
/// wallet itself. Refused once invite mode is on (`bindReferrerClosed`): a
/// wallet then gets its referrer from the code it joins with.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct BindReferrer {
    #[serde(with = "serde_util::address")]
    pub referrer: Address,
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl BindReferrer {
    pub fn new(referrer: Address) -> Self {
        Self {
            referrer,
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

/// Claims the wallet's one public referral code.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SetReferralCode {
    /// 3 to 16 lowercase letters and digits.
    pub code: String,
}

impl SetReferralCode {
    /// Drops a leading `@` and lowercases the code, as the chain expects.
    pub fn new(code: &str) -> Self {
        Self {
            code: code.trim().trim_start_matches('@').to_lowercase(),
        }
    }
}

/// Moves all unclaimed referral rewards to the wallet's master account.
/// EIP-712, signed by the wallet itself.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct ClaimReferralRewards {
    /// See [`DEFAULT_SIGNATURE_CHAIN_ID`].
    pub signature_chain_id: u64,
}

impl Default for ClaimReferralRewards {
    fn default() -> Self {
        Self {
            signature_chain_id: DEFAULT_SIGNATURE_CHAIN_ID,
        }
    }
}

// ─── Protocol vault ──────────────────────────────────────────────────────────

/// Deposits USDC from the signer's master account into the vault.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct VaultDeposit {
    #[serde(with = "rust_decimal::serde::str")]
    pub amount: Decimal,
}

/// Locks the shares `amount` USDC is worth; they pay out after the vault's
/// withdrawal delay.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct VaultRequestWithdraw {
    /// At most 6 decimal places. `None` withdraws the whole balance.
    #[serde(with = "serde_util::vault_amount")]
    pub amount: Option<Decimal>,
}

/// Pays out a matured withdrawal to its owner. Anyone may send it.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct VaultCompleteWithdraw {
    pub withdrawal_id: u64,
}
