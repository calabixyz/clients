use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

use super::StrategyKind;

/// `GET /v1/vault`: the protocol vault.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultResponse {
    pub owner: Address,
    /// Net asset value in USDC: the sum of the strategies' equity.
    pub nav: Decimal,
    pub nav_per_share: Decimal,
    pub total_shares: Decimal,
    /// Shares locked by requested withdrawals.
    pub locked_shares: Decimal,
    /// `0` refuses every deposit.
    pub deposit_cap: Decimal,
    pub withdrawal_delay_ms: u64,
    pub strategies: Vec<VaultStrategyView>,
    /// Block time of the state read.
    pub time: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultStrategyView {
    pub strategy: StrategyKind,
    pub address: Address,
    pub equity: Decimal,
}

/// `GET /v1/vault/accounts/:address`: one wallet's part of the vault.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultAccountResponse {
    pub address: Address,
    /// Shares no requested withdrawal locks.
    pub shares: Decimal,
    /// USDC value of the free shares: the most a withdrawal request accepts.
    pub value: Decimal,
    pub nav_per_share: Decimal,
    /// Requested withdrawals not completed yet, oldest first.
    pub withdrawals: Vec<VaultWithdrawalView>,
    pub time: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultWithdrawalView {
    pub withdrawal_id: u64,
    pub shares: Decimal,
    /// The value now. The payout is the value at completion.
    pub value: Decimal,
    /// Block time from which `vaultCompleteWithdraw` succeeds.
    pub mature_time: u64,
}
