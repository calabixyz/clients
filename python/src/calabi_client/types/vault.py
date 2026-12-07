from __future__ import annotations

from decimal import Decimal

from calabi_client.model import Model
from calabi_client.types.common import StrategyKind


class VaultStrategyView(Model):
    strategy: StrategyKind
    address: str
    equity: Decimal


class VaultResponse(Model):
    """`GET /v1/vault`: the protocol vault."""

    owner: str
    nav: Decimal
    """Net asset value in USDC: the sum of the strategies' equity."""
    nav_per_share: Decimal
    total_shares: Decimal
    locked_shares: Decimal
    """Shares locked by requested withdrawals."""
    deposit_cap: Decimal
    """`0` refuses every deposit."""
    withdrawal_delay_ms: int
    strategies: list[VaultStrategyView]
    time: int
    """Block time of the state read."""


class VaultWithdrawalView(Model):
    withdrawal_id: int
    shares: Decimal
    value: Decimal
    """The value now. The payout is the value at completion."""
    mature_time: int
    """Block time from which `vaultCompleteWithdraw` succeeds."""


class VaultAccountResponse(Model):
    """`GET /v1/vault/accounts/{address}`: one wallet's part of the vault."""

    address: str
    shares: Decimal
    """Shares no requested withdrawal locks."""
    value: Decimal
    """USDC value of the free shares: the most a withdrawal request accepts."""
    nav_per_share: Decimal
    withdrawals: list[VaultWithdrawalView]
    """Requested withdrawals not completed yet, oldest first."""
    time: int
