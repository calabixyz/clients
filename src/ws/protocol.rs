use std::{fmt, str::FromStr};

use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Deserializer, Serialize, Serializer, de::Error as _};
use serde_json::Value;

use crate::{
    ExchangeErrorView,
    types::{
        AccountState, CancelFailureView, CandleBar, CandleResolution, CandleSnapshot, FillView, L2Book,
        LedgerEntryView, MarginMode, MarketId, MarketState, MarketsResponse, OrderId, OrderRemovalReason, OrderView,
        TierLevel,
    },
};

/// The book depth of an `l2Book` subscription without `nlevels`.
pub const DEFAULT_BOOK_LEVELS: u8 = 10;

/// One entry of a `subscribe` or `unsubscribe` message.
#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "camelCase", rename_all_fields = "camelCase")]
pub enum Subscription {
    /// Every market's state. Live frames hold the markets that changed.
    Markets,
    Market {
        market_id: MarketId,
    },
    /// The top `nlevels` levels (1 to 10, default 10) of a book. Every frame
    /// is the whole top of the book.
    L2Book {
        market_id: MarketId,
        nlevels: Option<u8>,
    },
    Candle {
        market_id: MarketId,
        resolution: CandleResolution,
    },
    /// One account's changes. Only for an account that may trade.
    Account {
        address: Address,
    },
}

impl Subscription {
    /// The topic the server streams this subscription on.
    pub fn topic(&self) -> Topic {
        match *self {
            Self::Markets => Topic::Markets,
            Self::Market { market_id } => Topic::Market(market_id),
            Self::L2Book { market_id, nlevels } => Topic::L2Book {
                market_id,
                nlevels: nlevels.unwrap_or(DEFAULT_BOOK_LEVELS),
            },
            Self::Candle { market_id, resolution } => Topic::Candle { market_id, resolution },
            Self::Account { address } => Topic::Account(address),
        }
    }
}

/// A topic name, such as `l2Book::1::5` or `account::0x…`.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Topic {
    Markets,
    Market(MarketId),
    L2Book {
        market_id: MarketId,
        nlevels: u8,
    },
    Candle {
        market_id: MarketId,
        resolution: CandleResolution,
    },
    Account(Address),
}

impl fmt::Display for Topic {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Markets => f.write_str("markets"),
            Self::Market(market_id) => write!(f, "market::{market_id}"),
            Self::L2Book { market_id, nlevels } => write!(f, "l2Book::{market_id}::{nlevels}"),
            Self::Candle { market_id, resolution } => write!(f, "candle::{market_id}::{}", resolution.as_str()),
            Self::Account(address) => write!(f, "account::{address:#x}"),
        }
    }
}

#[derive(Debug, thiserror::Error)]
#[error("unknown topic {0:?}")]
pub struct ParseTopicError(String);

impl FromStr for Topic {
    type Err = ParseTopicError;

    fn from_str(topic: &str) -> Result<Self, Self::Err> {
        let parts: Vec<&str> = topic.split("::").collect();
        let parsed = match parts.as_slice() {
            ["markets"] => Some(Self::Markets),
            ["market", market_id] => market_id.parse().ok().map(Self::Market),
            ["l2Book", market_id, nlevels] => market_id
                .parse()
                .ok()
                .zip(nlevels.parse().ok())
                .map(|(market_id, nlevels)| Self::L2Book { market_id, nlevels }),
            ["candle", market_id, resolution] => market_id
                .parse()
                .ok()
                .zip(CandleResolution::parse(resolution))
                .map(|(market_id, resolution)| Self::Candle { market_id, resolution }),
            ["account", address] => address.parse().ok().map(Self::Account),
            _ => None,
        };
        parsed.ok_or_else(|| ParseTopicError(topic.to_owned()))
    }
}

impl Serialize for Topic {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.collect_str(self)
    }
}

impl<'de> Deserialize<'de> for Topic {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        String::deserialize(deserializer)?.parse().map_err(D::Error::custom)
    }
}

/// A message from the client.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "method", rename_all = "camelCase")]
pub enum ClientMessage {
    /// Answered with a `subscriptionError` per refused entry, then
    /// `subscribed`, then one snapshot per accepted topic.
    Subscribe {
        /// Echoed in the acknowledgement.
        id: Option<u64>,
        subscription: Vec<Subscription>,
    },
    Unsubscribe {
        id: Option<u64>,
        subscription: Vec<Subscription>,
    },
    /// An application-level ping, answered with `pong`.
    Ping,
}

/// A message from the server.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "camelCase", try_from = "RawServerMessage")]
pub enum ServerMessage {
    /// The first message of every connection.
    Connected,
    /// Answers every `subscribe` with the topics it accepted.
    Subscribed {
        id: Option<u64>,
        topics: Vec<Topic>,
    },
    /// Answers an `unsubscribe`. With `id: None`, follows the
    /// `subscriptionError` of a subscription the server ended.
    Unsubscribed {
        id: Option<u64>,
        topics: Vec<Topic>,
    },
    /// A snapshot or a live update of a topic, in ledger order.
    Stream {
        topic: Topic,
        data: StreamData,
    },
    Pong,
    /// A request failed. The connection stays open.
    Error(ExchangeErrorView),
    /// A subscription entry was refused, or the server ended a subscription.
    /// `topic` is `None` when the entry did not parse.
    SubscriptionError {
        #[serde(flatten)]
        error: ExchangeErrorView,
        topic: Option<Topic>,
    },
    /// Frames of the topic were lost. A fresh snapshot follows: replace the
    /// topic's state with it.
    Resync {
        topic: Topic,
    },
}

/// The `data` of a `stream` frame, typed by its topic.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(untagged)]
pub enum StreamData {
    /// `markets`. The snapshot holds every market, a live frame the ones that
    /// changed: upsert them by market id.
    Markets(MarketsResponse),
    Market(Box<MarketState>),
    L2Book(L2Book),
    /// The snapshot of a `candle` topic.
    CandleSnapshot(CandleSnapshot),
    /// A live `candle` frame: upsert it by open time.
    Candle(CandleBar),
    Account(Box<AccountFrame>),
}

impl StreamData {
    fn decode(topic: Topic, data: Value) -> Result<Self, serde_json::Error> {
        Ok(match topic {
            Topic::Markets => Self::Markets(serde_json::from_value(data)?),
            Topic::Market(_) => Self::Market(serde_json::from_value(data)?),
            Topic::L2Book { .. } => Self::L2Book(serde_json::from_value(data)?),
            Topic::Candle { .. } if data.get("candles").is_some() => {
                Self::CandleSnapshot(serde_json::from_value(data)?)
            }
            Topic::Candle { .. } => Self::Candle(serde_json::from_value(data)?),
            Topic::Account(_) => Self::Account(serde_json::from_value(data)?),
        })
    }
}

/// The wire form of [`ServerMessage`], before `data` is typed by its topic.
#[derive(Deserialize)]
#[serde(tag = "type", rename_all = "camelCase")]
enum RawServerMessage {
    Connected,
    Subscribed {
        id: Option<u64>,
        topics: Vec<Topic>,
    },
    Unsubscribed {
        id: Option<u64>,
        topics: Vec<Topic>,
    },
    Stream {
        topic: Topic,
        data: Value,
    },
    Pong,
    Error(ExchangeErrorView),
    SubscriptionError {
        #[serde(flatten)]
        error: ExchangeErrorView,
        topic: Option<Topic>,
    },
    Resync {
        topic: Topic,
    },
}

impl TryFrom<RawServerMessage> for ServerMessage {
    type Error = serde_json::Error;

    fn try_from(raw: RawServerMessage) -> Result<Self, serde_json::Error> {
        Ok(match raw {
            RawServerMessage::Connected => Self::Connected,
            RawServerMessage::Subscribed { id, topics } => Self::Subscribed { id, topics },
            RawServerMessage::Unsubscribed { id, topics } => Self::Unsubscribed { id, topics },
            RawServerMessage::Stream { topic, data } => Self::Stream {
                topic,
                data: StreamData::decode(topic, data)?,
            },
            RawServerMessage::Pong => Self::Pong,
            RawServerMessage::Error(error) => Self::Error(error),
            RawServerMessage::SubscriptionError { error, topic } => Self::SubscriptionError { error, topic },
            RawServerMessage::Resync { topic } => Self::Resync { topic },
        })
    }
}

/// The `data` of an `account` topic frame. The snapshot is `AccountState`;
/// the frames after it are the account's changes, in ledger order.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "camelCase", rename_all_fields = "camelCase")]
#[non_exhaustive]
pub enum AccountFrame {
    AccountState(Box<AccountState>),
    OrderUpdate(OrderUpdate),
    /// A fill of one of the account's orders. Partial fills of a resting
    /// order arrive as fills, not as order updates.
    Fill(FillUpdate),
    /// A balance movement other than trading and funding.
    MarginUpdate(LedgerEntryView),
    PositionUpdate(PositionUpdate),
    FundingSettled(FundingSettlement),
    LeverageChanged {
        market_id: MarketId,
        leverage: Decimal,
    },
    MarginModeChanged {
        market_id: MarketId,
        margin_mode: MarginMode,
    },
    /// The account moved to another fee tier.
    FeeTier {
        tier_level: TierLevel,
        volume_14d: Decimal,
        maker_fee_rate: Decimal,
        taker_fee_rate: Decimal,
    },
    CancelRejected {
        order_id: OrderId,
        error: ExchangeErrorView,
    },
    ModifyRejected {
        order_id: OrderId,
        error: ExchangeErrorView,
    },
    /// The orders a cancel-all could not cancel.
    CancelAllRejected {
        failures: Vec<CancelFailureView>,
    },
    /// One liquidation order run against the account. Its fills come first.
    LiquidationBatch(LiquidationBatchView),
    /// A slice of a bankrupt position moved by auto-deleveraging.
    PositionAdl(PositionAdlView),
}

/// One step of an order's life. An order gets exactly one terminal update
/// (`filled`, `cancelled` or `rejected`), and it is its last frame.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OrderUpdate {
    pub status: OrderUpdateStatus,
    /// Set for `cancelled` and `rejected`.
    pub reason: Option<OrderRemovalReason>,
    /// The order after this step.
    pub order: OrderView,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum OrderUpdateStatus {
    Resting,
    PartiallyFilled,
    /// The size was changed.
    Modified,
    Filled,
    Cancelled,
    Rejected,
    /// Parked until its trigger price.
    TriggerPending,
    /// A parked order fired. Its fills and its next update follow in the same
    /// block.
    Triggered,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FillUpdate {
    #[serde(flatten)]
    pub fill: FillView,
    /// The order's remaining size after this fill.
    pub remaining_size: Decimal,
    /// The wallet balance (cross) or the isolated margin after the fill.
    pub balance_after: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PositionUpdate {
    pub market_id: MarketId,
    /// Signed. `0` once closed.
    pub size: Decimal,
    pub entry_price: Decimal,
    /// Since the position opened. A full close starts a new record, so the
    /// closing frame reads `0`: the close itself is in the deltas.
    pub realized_pnl: Decimal,
    pub realized_funding: Decimal,
    pub isolated_margin: Option<Decimal>,
    pub margin_mode: MarginMode,
    pub reason: PositionUpdateReason,
    pub realized_pnl_delta: Decimal,
    pub realized_funding_delta: Decimal,
    pub balance_after: Decimal,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
#[non_exhaustive]
pub enum PositionUpdateReason {
    Fill,
    FundingSettlement,
    Liquidation,
    Adl,
    VaultTakeover,
    /// The collateral of an isolated position changed and its size did not.
    IsolatedMarginChange,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FundingSettlement {
    pub market_id: MarketId,
    pub funding_rate: Decimal,
    pub oracle_price: Decimal,
    pub position_size: Decimal,
    /// Positive when received, negative when paid.
    pub payment: Decimal,
    pub balance_after: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LiquidationBatchView {
    /// The margin group: `None` for the cross pool, else the isolated
    /// position's market.
    pub scope: Option<MarketId>,
    pub market_id: MarketId,
    /// Whether the whole group was closed out rather than reduced.
    pub aggressive: bool,
    pub target_size: Decimal,
    pub filled_size: Decimal,
    pub average_price: Decimal,
    pub realized_pnl: Decimal,
    pub cancelled_orders: u32,
    pub equity_after: Decimal,
    pub maintenance_margin_after: Decimal,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PositionAdlView {
    pub bankrupt_account: Address,
    pub counterparty_account: Address,
    pub scope: Option<MarketId>,
    pub market_id: MarketId,
    pub size: Decimal,
    pub price: Decimal,
    pub bankruptcy_deficit: Decimal,
    pub counterparty_kind: AdlCounterpartyKind,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum AdlCounterpartyKind {
    /// A winning account, deleveraged at the mark.
    User,
    /// The vault's backstop, taking over at the bankruptcy price.
    Vault,
}
