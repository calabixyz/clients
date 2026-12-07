"""The outcome of a transaction, and what it did."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import msgspec

from calabi_client.errors import ApiError, ErrorDetails, ExchangeErrorView, TransactionFailedError
from calabi_client.model import Model
from calabi_client.types.common import (
    MarginMode,
    OrderRemovalReason,
    OrderSide,
    OrderStatus,
)

# ─── Results ─────────────────────────────────────────────────────────────────


class OrderResult(Model):
    """One placed order, aggregated over its fills in this transaction."""

    order_id: int
    client_order_id: int | None
    market_id: int
    side: OrderSide
    order_status: OrderStatus
    reason: OrderRemovalReason | None
    """Set when the order was cancelled or rejected."""
    requested_size: Decimal
    size: Decimal
    """The accepted size, after the reduce-only clamp."""
    filled_size: Decimal
    resting_size: Decimal
    average_price: Decimal | None
    fee: Decimal
    realized_pnl: Decimal
    fill_count: int


class PlaceOrderResult(Model):
    orders: list[OrderResult]
    """One entry per order, in the payload's order."""


class ModifyResultView(Model):
    """The order fields are `None` when the order is unknown or not the caller's."""

    order_id: int
    modify_status: str
    """`modified` or `rejected`."""
    error: ExchangeErrorView | None
    client_order_id: int | None
    market_id: int | None
    side: OrderSide | None
    previous_remaining_size: Decimal | None
    remaining_size: Decimal | None
    margin_delta: Decimal
    """Margin reserved (positive) or released (negative)."""


class CancelResultView(Model):
    """The order fields are `None` when the order is unknown or not the caller's."""

    order_id: int
    cancel_status: str
    """`cancelled` or `rejected`."""
    error: ExchangeErrorView | None
    client_order_id: int | None
    market_id: int | None
    side: OrderSide | None
    cancelled_size: Decimal
    released_margin: Decimal


class CancelFailureView(Model):
    order_id: int
    error: ExchangeErrorView


class CancelAllResultView(Model):
    cancelled_order_ids: list[int]
    failed: list[CancelFailureView]


class CancelOrdersResultView(Model, omit_defaults=True):
    """One of the two is set: `orders` for a list of ids, `all` for a
    cancel-all."""

    orders: list[CancelResultView] | None = None
    """One entry per order id, in the payload's order."""
    all: CancelAllResultView | None = None


class CloidCancelResultView(Model):
    client_order_id: int
    order_id: int | None
    """The order that held the id. `None` when no open order holds it."""
    cancel_status: str
    error: ExchangeErrorView | None
    market_id: int | None
    side: OrderSide | None
    cancelled_size: Decimal
    released_margin: Decimal


class CancelByCloidResultView(Model):
    orders: list[CloidCancelResultView]
    """One entry per client order id, in the payload's order."""


class PositionTpSlResult(Model):
    """The position's legs after the change."""

    market_id: int
    take_profit: int | None
    stop_loss: int | None


class BracketOrderResult(Model):
    order: OrderResult
    take_profit: int | None
    stop_loss: int | None


class SetLeverageResult(Model):
    market_id: int
    leverage: Decimal


class SetMarginModeResult(Model):
    market_id: int
    margin_mode: MarginMode


class CreateSubaccountResult(Model):
    number: int
    """1 to 7."""
    address: str


class RequestWithdrawalResult(Model):
    asset_id: int
    amount: Decimal
    """The total debit."""
    fee: Decimal
    net_amount: Decimal
    """What the bridge pays out on Arbitrum."""


class TransferResult(Model):
    from_: str = msgspec.field(name="from")
    to: str
    asset_id: int
    amount: Decimal


class VaultDepositResult(Model):
    amount: Decimal
    shares_minted: Decimal
    nav_per_share: Decimal


class VaultRequestWithdrawResult(Model):
    withdrawal_id: int
    shares: Decimal
    mature_time: int
    """Block time from which the withdrawal can be completed."""


class VaultCompleteWithdrawResult(Model):
    withdrawal_id: int
    owner: str
    shares_burned: Decimal
    amount: Decimal
    nav_per_share: Decimal


class RegisterTradingKeyResult(Model):
    owner: str
    trading_key: str
    name: str


class RevokeTradingKeyResult(Model):
    owner: str
    trading_key: str


class RenameTradingKeyResult(Model):
    owner: str
    trading_key: str
    name: str


class AdjustIsolatedMarginResult(Model):
    market_id: int
    amount: Decimal
    isolated_margin: Decimal
    """The collateral after the change."""


class TakerQueued(Model):
    """The order waits for the taker delay and the wait for its result ran out.
    It runs in the first block at or after `release_at_ms`, and cannot be
    cancelled."""

    seq: int
    release_at_ms: int


ExecutionResult = (
    PlaceOrderResult
    | ModifyResultView
    | CancelOrdersResultView
    | CancelByCloidResultView
    | SetLeverageResult
    | SetMarginModeResult
    | CreateSubaccountResult
    | RequestWithdrawalResult
    | TransferResult
    | VaultDepositResult
    | VaultRequestWithdrawResult
    | VaultCompleteWithdrawResult
    | RegisterTradingKeyResult
    | RevokeTradingKeyResult
    | RenameTradingKeyResult
    | PositionTpSlResult
    | BracketOrderResult
    | AdjustIsolatedMarginResult
    | TakerQueued
)

#: Each result type by the payload tag it comes under.
RESULT_TYPES: dict[str, type[ExecutionResult]] = {
    "placeOrder": PlaceOrderResult,
    "modifyOrderSize": ModifyResultView,
    "cancelOrders": CancelOrdersResultView,
    "cancelByCloid": CancelByCloidResultView,
    "setLeverage": SetLeverageResult,
    "setMarginMode": SetMarginModeResult,
    "createSubaccount": CreateSubaccountResult,
    "requestWithdrawal": RequestWithdrawalResult,
    "transfer": TransferResult,
    "vaultDeposit": VaultDepositResult,
    "vaultRequestWithdraw": VaultRequestWithdrawResult,
    "vaultCompleteWithdraw": VaultCompleteWithdrawResult,
    "registerTradingKey": RegisterTradingKeyResult,
    "revokeTradingKey": RevokeTradingKeyResult,
    "renameTradingKey": RenameTradingKeyResult,
    "setPositionTpSl": PositionTpSlResult,
    "placeBracketOrder": BracketOrderResult,
    "adjustIsolatedMargin": AdjustIsolatedMarginResult,
    "takerQueued": TakerQueued,
}

_RESULT_TAGS = {cls: tag for tag, cls in RESULT_TYPES.items()}


def result_from_json(data: Any) -> ExecutionResult:
    """A result tagged by its payload: `{"placeOrder": {...}}`."""
    if not isinstance(data, dict) or len(data) != 1:
        raise ValueError(f"a result is an object with one key, got {data!r}")
    ((tag, body),) = data.items()
    cls = RESULT_TYPES.get(tag)
    if cls is None:
        raise ValueError(f"unknown result {tag!r}")
    return msgspec.convert(body, cls)


def result_to_json(result: ExecutionResult) -> dict[str, Any]:
    return {_RESULT_TAGS[type(result)]: msgspec.to_builtins(result)}


# ─── Outcomes ────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class CommittedTransaction:
    """Executed and committed. Soft rejections (a post-only order that would
    cross, a cancel of an unknown order) are inside `result`."""

    hash: str
    account: str | None
    nonce: int | None
    result: ExecutionResult | None
    """`None` for payloads with nothing to report, such as
    `claimReferralRewards`."""

    @classmethod
    def from_json(cls, data: Any) -> CommittedTransaction:
        return cls(
            hash=data["hash"],
            account=data["account"],
            nonce=data["nonce"],
            result=None if data.get("result") is None else result_from_json(data["result"]),
        )

    def to_json(self) -> dict[str, Any]:
        body: dict[str, Any] = {"hash": self.hash, "account": self.account, "nonce": self.nonce}
        if self.result is not None:
            body["result"] = result_to_json(self.result)
        return body


class FailedTransaction(Model):
    """Committed, but the payload failed. The nonce is used."""

    hash: str
    account: str | None
    nonce: int | None
    error: ErrorDetails


#: The final outcome of a transaction, as the submit and lookup routes answer
#: it. An `ErrorDetails` means nothing happened: refused, discarded, expired,
#: or no outcome by the deadline (`transactionNotIncluded`). The nonce is not
#: used. The API never answers "pending".
TransactionOutcome = CommittedTransaction | FailedTransaction | ErrorDetails


def outcome_from_json(data: Any) -> TransactionOutcome:
    """`{"status": "ok" | "failed" | "err", "details": {...}}`."""
    if not isinstance(data, dict) or set(data) != {"status", "details"}:
        raise ValueError("an outcome has exactly `status` and `details`")
    status, details = data["status"], data["details"]
    if status == "ok":
        return CommittedTransaction.from_json(details)
    if status == "failed":
        return msgspec.convert(details, FailedTransaction)
    if status == "err":
        return msgspec.convert(details, ErrorDetails)
    raise ValueError(f"unknown outcome status {status!r}")


def outcome_to_json(outcome: TransactionOutcome) -> dict[str, Any]:
    if isinstance(outcome, CommittedTransaction):
        return {"status": "ok", "details": outcome.to_json()}
    if isinstance(outcome, FailedTransaction):
        return {"status": "failed", "details": msgspec.to_builtins(outcome)}
    return {"status": "err", "details": msgspec.to_builtins(outcome)}


def committed(outcome: TransactionOutcome) -> CommittedTransaction:
    """The committed transaction, or the error the outcome stands for."""
    if isinstance(outcome, CommittedTransaction):
        return outcome
    if isinstance(outcome, FailedTransaction):
        raise TransactionFailedError(outcome)
    raise ApiError(outcome)


@dataclass(frozen=True, slots=True, kw_only=True)
class InviteRedeemResponse:
    """`POST /v1/invite/redeem`."""

    referrer: str
    registration: TransactionOutcome
    """The outcome of the trading key registration. The join stands even if it
    did not commit."""

    @classmethod
    def from_json(cls, data: Any) -> InviteRedeemResponse:
        return cls(referrer=data["referrer"], registration=outcome_from_json(data["registration"]))

    def to_json(self) -> dict[str, Any]:
        return {"referrer": self.referrer, "registration": outcome_to_json(self.registration)}
