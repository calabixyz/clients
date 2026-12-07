use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use super::TransactionOutcome;

/// `GET /v1/referral/config`: the referral and invite rules in force.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReferralConfigView {
    pub invite_mode: bool,
    /// The referrer's share of each positive fee its referee pays.
    pub reward_rate: Decimal,
    /// Referee volume that earns a reward. `None` is no cap.
    pub reward_volume_cap_usdc: Option<Decimal>,
    pub referee_discount_rate: Decimal,
    pub referee_discount_volume_usdc: Decimal,
    /// Lifetime volume that earns one seat.
    pub invite_volume_usdc: Decimal,
}

/// `GET /v1/referral/codes/:code`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReferralCodeView {
    pub code: String,
    /// The referrer a wallet joining with this code gets.
    pub owner: Address,
    /// `0` means a join with this code fails.
    pub seats_left: u64,
}

/// `GET /v1/invite-codes/:code`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct InviteCodeView {
    pub code: String,
    pub creator: Address,
    pub used: bool,
    /// Whether a new wallet can join with it now.
    pub usable: bool,
}

/// `GET /v1/accounts/:address/referral`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReferralSummary {
    pub address: Address,
    pub code: Option<String>,
    pub referrer: Option<Address>,
    pub referee_discount: Option<RefereeDiscount>,
    pub lifetime_volume: Decimal,
    pub seats: InviteSeats,
    pub volume_to_next_seat_usdc: Decimal,
    pub reward_rate: Decimal,
    pub referred_count: u64,
    pub rewards_total: Decimal,
    /// What `claimReferralRewards` moves to the master account.
    pub unclaimed_rewards: Decimal,
}

/// A referred wallet's fee discount.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RefereeDiscount {
    pub rate: Decimal,
    pub volume_cap: Decimal,
    pub volume_used: Decimal,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct InviteSeats {
    pub earned: u64,
    pub granted: u64,
    pub joined: u64,
    /// Seats set aside by unused invite codes.
    pub codes: u64,
    pub free: u64,
}

/// `GET /v1/accounts/:address/referees`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RefereesResponse {
    pub referees: Vec<RefereeView>,
    pub next_cursor: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RefereeView {
    pub address: Address,
    pub bound_at: u64,
    pub fees_paid: Decimal,
    pub rewards: Decimal,
}

/// The answer to every invite-code request.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct InviteCodesResponse {
    /// The wallet's unused codes.
    pub codes: Vec<OwnInviteCode>,
    pub seats: InviteSeats,
    /// The code a `create` made.
    pub created: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OwnInviteCode {
    pub code: String,
    pub created_at: u64,
}

/// `POST /v1/invite/redeem`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct InviteRedeemResponse {
    pub referrer: Address,
    /// The outcome of the trading key registration. The join stands even if
    /// it did not commit.
    pub registration: TransactionOutcome,
}
