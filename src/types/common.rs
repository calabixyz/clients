use serde::{Deserialize, Serialize};

pub type MarketId = u64;
pub type OrderId = u64;
pub type AssetId = u64;
pub type TradeId = u64;

/// The asset id of USDC, the only collateral.
pub const USDC: AssetId = 0;

// The three enums below are also part of the signed bytes: BCS writes the
// variant index, so the variant order is fixed.

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum OrderSide {
    Buy,
    Sell,
}

impl OrderSide {
    pub fn opposite(self) -> Self {
        match self {
            Self::Buy => Self::Sell,
            Self::Sell => Self::Buy,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum TimeInForce {
    /// Rests until filled or cancelled.
    #[serde(rename = "gtc")]
    GoodTilCancelled,
    /// Fills what it can at once; the rest is cancelled.
    #[serde(rename = "ioc")]
    ImmediateOrCancel,
    /// Rests without taking liquidity; rejected if it would cross.
    #[serde(rename = "po")]
    PostOnly,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum MarginMode {
    Cross,
    Isolated,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum MarketType {
    Perpetual,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum MarketStatus {
    Initializing,
    Active,
    Paused,
    /// Accepts resting orders only.
    PostOnly,
    Closed,
    Tombstoned,
}

impl MarketStatus {
    pub fn accepts_orders(self) -> bool {
        matches!(self, Self::Active | Self::PostOnly)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum TierLevel {
    Tier1,
    Tier2,
    Tier3,
    Tier4,
    Tier5,
    Vip1,
    Vip2,
    Vip3,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum AccountHealthStatus {
    Healthy,
    /// No equity left for new exposure.
    AtRisk,
    /// Equity below the maintenance margin.
    Liquidatable,
}

/// The type of an open or historical order.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum OrderKind {
    Limit,
    Market,
    StopLoss,
    TakeProfit,
}

/// How a stop-loss or take-profit was placed.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum TriggerOrigin {
    /// A `placeOrder` trigger order.
    Standalone,
    /// A leg of `setPositionTpSl`.
    Position,
    /// A leg of `placeBracketOrder`.
    Bracket,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum OrderStatus {
    Resting,
    PartiallyFilled,
    Filled,
    Cancelled,
    /// Never open: it neither traded nor rested.
    Rejected,
    /// A stop-loss or take-profit waiting for its trigger price.
    TriggerPending,
}

/// Why an order closed or was rejected.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum OrderRemovalReason {
    Filled,
    Cancelled,
    LiquidationCancel,
    /// The maker side of a self-match.
    ExpiredMaker,
    PoWouldCross,
    IocRemainder,
    /// A fill closed or flipped the position the order was sized against.
    ReduceOnlyStale,
    GhostEntry,
    InvalidSize,
    NoLiquidity,
    /// The mark moved too far from the resting price.
    PriceThroughMark,
    /// A fired trigger order failed a placement check.
    TriggerCancelled,
    /// A position leg replaced by `setPositionTpSl`.
    Replaced,
    /// A bracket leg whose entry closed unfilled.
    EntryClosed,
    InsufficientMargin,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum FillLiquidity {
    Maker,
    Taker,
}

/// What a fill did to the position.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum FillDirection {
    OpenLong,
    OpenShort,
    CloseLong,
    CloseShort,
    LongToShort,
    ShortToLong,
}

/// A balance movement other than trading and funding.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum LedgerEntryKind {
    Deposit,
    TransferIn,
    TransferOut,
    Withdrawal,
    Adl,
    VaultDeposit,
    VaultWithdrawal,
    VaultAllocationOut,
    VaultAllocationIn,
    FeeRevenue,
    ReferralReward,
    VaultTakeover,
    BackstopLossCover,
}

impl LedgerEntryKind {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Deposit => "deposit",
            Self::TransferIn => "transferIn",
            Self::TransferOut => "transferOut",
            Self::Withdrawal => "withdrawal",
            Self::Adl => "adl",
            Self::VaultDeposit => "vaultDeposit",
            Self::VaultWithdrawal => "vaultWithdrawal",
            Self::VaultAllocationOut => "vaultAllocationOut",
            Self::VaultAllocationIn => "vaultAllocationIn",
            Self::FeeRevenue => "feeRevenue",
            Self::ReferralReward => "referralReward",
            Self::VaultTakeover => "vaultTakeover",
            Self::BackstopLossCover => "backstopLossCover",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CandleResolution {
    #[serde(rename = "1m")]
    OneMinute,
    #[serde(rename = "5m")]
    FiveMinutes,
    #[serde(rename = "15m")]
    FifteenMinutes,
    #[serde(rename = "1h")]
    OneHour,
    #[serde(rename = "4h")]
    FourHours,
    #[serde(rename = "1d")]
    OneDay,
}

impl CandleResolution {
    pub const ALL: [Self; 6] = [
        Self::OneMinute,
        Self::FiveMinutes,
        Self::FifteenMinutes,
        Self::OneHour,
        Self::FourHours,
        Self::OneDay,
    ];

    pub fn as_str(self) -> &'static str {
        match self {
            Self::OneMinute => "1m",
            Self::FiveMinutes => "5m",
            Self::FifteenMinutes => "15m",
            Self::OneHour => "1h",
            Self::FourHours => "4h",
            Self::OneDay => "1d",
        }
    }

    pub fn parse(text: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|resolution| resolution.as_str() == text)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum PortfolioRange {
    #[serde(rename = "1d")]
    OneDay,
    #[serde(rename = "1w")]
    OneWeek,
    #[serde(rename = "30d")]
    ThirtyDays,
    #[serde(rename = "all")]
    All,
}

impl PortfolioRange {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::OneDay => "1d",
            Self::OneWeek => "1w",
            Self::ThirtyDays => "30d",
            Self::All => "all",
        }
    }
}

/// A strategy account of the protocol vault.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum StrategyKind {
    TreasuryReserve,
    MarketMaking,
    LiquidationBackstop,
}
