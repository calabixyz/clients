from __future__ import annotations

from decimal import Decimal

from calabi_client.model import Model


class LeaderboardRow(Model):
    wallet: str
    """The owner of the accounts the row adds up."""
    pnl: Decimal
    """`realized_pnl + unrealized_pnl`."""
    realized_pnl: Decimal
    """In the window: each fill's realized PnL minus its fee, plus funding."""
    unrealized_pnl: Decimal
    """The open positions at the mark price, at `time`. Not limited to the window."""
    volume: Decimal
    """Price times size of the window's fills, maker and taker."""
    win_rate: Decimal | None
    """Share (0 to 1, 4 decimal places) of the window's closing orders that made
    a realized PnL above their fees. `None`: no closing order."""


class LeaderboardResponse(Model):
    """`GET /v1/leaderboard`: the wallets with a fill at or after `start_time`,
    highest `pnl` first, at most 500. A row adds up the wallet and all its
    subaccounts. The protocol vault and the server's own trading wallets are
    not listed. Amounts are USDC."""

    start_time: int | None
    """The start of the window, as requested. `None`: from the first block."""
    time: int
    """Block time of the state the unrealized PnL is read at."""
    rows: list[LeaderboardRow]
