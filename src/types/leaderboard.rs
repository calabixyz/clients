use alloy_primitives::Address;
use rust_decimal::Decimal;
use serde::{Deserialize, Serialize};

/// `GET /v1/leaderboard`: the wallets with a fill at or after `start_time`,
/// highest `pnl` first, at most 500. A row adds up the wallet and all its
/// subaccounts. The protocol vault and the server's own trading wallets are
/// not listed. Amounts are USDC.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LeaderboardResponse {
    /// The start of the window, as requested. `None`: from the first block.
    pub start_time: Option<u64>,
    /// Block time of the state the unrealized PnL is read at.
    pub time: u64,
    pub rows: Vec<LeaderboardRow>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LeaderboardRow {
    /// The owner of the accounts the row adds up.
    pub wallet: Address,
    /// `realized_pnl + unrealized_pnl`.
    pub pnl: Decimal,
    /// In the window: each fill's realized PnL minus its fee, plus funding.
    pub realized_pnl: Decimal,
    /// The open positions at the mark price, at `time`. Not limited to the
    /// window.
    pub unrealized_pnl: Decimal,
    /// Price × size of the window's fills, maker and taker.
    pub volume: Decimal,
    /// Share (0 to 1, 4 decimal places) of the window's closing orders that
    /// made a realized PnL above their fees. `None`: no closing order.
    pub win_rate: Option<Decimal>,
}
