"""Errors of the API and of this package.

`code` names the condition. Codes are unique across the API, so match on the
code alone: `error.code == ErrorCode.INSUFFICIENT_MARGIN`. `message` is a fixed
text per code. `data` holds the condition's values, such as `required` and
`available`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Any

from calabi_client.model import Model

if TYPE_CHECKING:
    from calabi_client.types.outcome import FailedTransaction


class ErrorCode(StrEnum):
    """The codes a user can get. A server may send a code this version does not
    list: `code` fields are plain strings, so compare them to these members."""

    # Raised by the API itself.
    INVALID_PAYLOAD = "invalidPayload"
    """The body of a transaction submit is not a transaction request: not
    JSON, an unknown or missing field, or a value of the wrong type. The
    other checks of a submit have their own codes."""
    INVALID_REQUEST = "invalidRequest"
    INVALID_ADDRESS = "invalidAddress"
    INVALID_HASH = "invalidHash"
    EXPIRY_OUT_OF_RANGE = "expiryOutOfRange"
    TRANSACTION_NOT_FOUND = "transactionNotFound"
    TRANSACTION_NOT_INCLUDED = "transactionNotIncluded"
    """No outcome by the deadline. The transaction can still execute until it
    expires: send the same signed bytes again to learn the outcome."""
    RATE_LIMITED = "rateLimited"
    PAYLOAD_TOO_LARGE = "payloadTooLarge"
    NOT_FOUND = "notFound"
    METHOD_NOT_ALLOWED = "methodNotAllowed"
    INTERNAL = "internal"
    """The server failed. `data.errorId` names the failure in its log."""
    SERVICE_UNAVAILABLE = "serviceUnavailable"
    """Nothing happened. Retry later; resending the same signed bytes is
    safe."""
    API_DISABLED = "apiDisabled"
    MARKET_NOT_FOUND = "marketNotFound"
    INVALID_NLEVELS = "invalidNlevels"
    INVALID_RESOLUTION = "invalidResolution"
    INVALID_CURSOR = "invalidCursor"
    INVALID_LIMIT = "invalidLimit"
    INVALID_TIME_RANGE = "invalidTimeRange"
    INVALID_HISTORY_KIND = "invalidHistoryKind"
    INVALID_TOPIC = "invalidTopic"
    UNKNOWN_MARKET = "unknownMarket"
    TOO_MANY_SUBSCRIPTIONS = "tooManySubscriptions"
    REFERRAL_CODE_NOT_FOUND = "referralCodeNotFound"
    INVITE_CODE_NOT_FOUND = "inviteCodeNotFound"
    INVITE_CODE_USED = "inviteCodeUsed"
    TOO_MANY_INVITE_CODES = "tooManyInviteCodes"
    SIGNATURE_EXPIRED = "signatureExpired"

    # Envelope checks.
    INVALID_SIGNATURE = "invalidSignature"
    INVALID_NONCE = "invalidNonce"
    NONCE_ALREADY_USED = "nonceAlreadyUsed"
    TRANSACTION_EXPIRED = "transactionExpired"
    BAD_CHAIN_ID = "badChainId"
    INVALID_PAYLOAD_FIELD = "invalidPayloadField"

    # Accounts and authorization.
    ACCOUNT_NOT_FOUND_DEPOSIT_FIRST = "accountNotFoundDepositFirst"
    SIGNER_NOT_AUTHORIZED_FOR_ACCOUNT = "signerNotAuthorizedForAccount"
    UNAUTHORIZED_ORDER_CANCEL = "unauthorizedOrderCancel"
    UNAUTHORIZED_ORDER_MODIFY = "unauthorizedOrderModify"
    NOT_WHITELISTED = "notWhitelisted"
    TRADING_KEY_ALREADY_REGISTERED = "tradingKeyAlreadyRegistered"
    TRANSACTION_ACCOUNT_MUST_EQUAL_SIGNER = "transactionAccountMustEqualSigner"
    TRADING_KEY_MUST_TARGET_MASTER_ACCOUNT = "tradingKeyMustTargetMasterAccount"
    TRADING_KEY_NOT_FOUND = "tradingKeyNotFound"
    TRADING_KEY_NOT_OWNED_BY_ACCOUNT = "tradingKeyNotOwnedByAccount"
    TRADING_KEY_NAME_TOO_LONG = "tradingKeyNameTooLong"
    SUBACCOUNT_LIMIT_REACHED = "subaccountLimitReached"
    SAME_ACCOUNT = "sameAccount"
    CANNOT_CHANGE_MARGIN_MODE = "cannotChangeMarginMode"
    CANNOT_CHANGE_LEVERAGE_WITH_OPEN_ORDERS = "cannotChangeLeverageWithOpenOrders"
    CANNOT_LOWER_ISOLATED_LEVERAGE = "cannotLowerIsolatedLeverage"
    INVALID_LEVERAGE = "invalidLeverage"
    NO_ISOLATED_POSITION = "noIsolatedPosition"
    INSUFFICIENT_BALANCE = "insufficientBalance"
    INVALID_TRANSFER_AMOUNT = "invalidTransferAmount"
    WITHDRAWAL_AMOUNT_BELOW_FEE = "withdrawalAmountBelowFee"
    INVALID_WITHDRAWAL_FEE = "invalidWithdrawalFee"

    # Referrals and invites.
    SELF_REFERRAL = "selfReferral"
    INVALID_REFERRER = "invalidReferrer"
    REFERRER_NOT_WHITELISTED = "referrerNotWhitelisted"
    REFERRER_ALREADY_BOUND = "referrerAlreadyBound"
    REFERRER_NOT_QUALIFIED = "referrerNotQualified"
    BIND_REFERRER_CLOSED = "bindReferrerClosed"
    INVITES_NOT_ENABLED = "invitesNotEnabled"
    REFERRAL_CODE_ALREADY_OWNED = "referralCodeAlreadyOwned"
    REFERRAL_CODE_TAKEN = "referralCodeTaken"
    NO_SEATS = "noSeats"
    NO_SEATS_LEFT = "noSeatsLeft"
    ALREADY_HAS_ACCESS = "alreadyHasAccess"
    ACCESS_REVOKED = "accessRevoked"
    INVITER_NO_ACCESS = "inviterNoAccess"
    NO_REFERRAL_REWARDS = "noReferralRewards"

    # Markets and orders.
    MARKET_NOT_ACCEPTING_ORDERS = "marketNotAcceptingOrders"
    MARKET_POST_ONLY_MODE = "marketPostOnlyMode"
    INVALID_ORDER_SIZE = "invalidOrderSize"
    INVALID_LOT_SIZE = "invalidLotSize"
    INVALID_TICK_SIZE = "invalidTickSize"
    INVALID_PRICE = "invalidPrice"
    INVALID_SLIPPAGE = "invalidSlippage"
    REDUCE_ONLY_NO_POSITION = "reduceOnlyNoPosition"
    REDUCE_ONLY_SIZE_EXCEEDS_POSITION = "reduceOnlySizeExceedsPosition"
    TOO_MANY_RESTING_ORDERS = "tooManyRestingOrders"
    ORDER_NOTIONAL_TOO_LARGE = "orderNotionalTooLarge"
    ORDER_PRICE_OUTSIDE_BAND = "orderPriceOutsideBand"
    INVALID_TRIGGER_PRICE = "invalidTriggerPrice"
    TRIGGER_LIMIT_TOO_FAR = "triggerLimitTooFar"
    TOO_MANY_TRIGGER_ORDERS = "tooManyTriggerOrders"
    INVALID_TRIGGER_ORDER = "invalidTriggerOrder"
    TAKER_QUEUE_FULL = "takerQueueFull"
    ISOLATED_MARGIN_ONLY = "isolatedMarginOnly"
    ORACLE_DEGRADED = "oracleDegraded"
    ORACLE_HALTED = "oracleHalted"
    ORACLE_STALE = "oracleStale"
    MARK_PRICE_UNAVAILABLE = "markPriceUnavailable"
    ORDER_NOT_FOUND = "orderNotFound"
    DUPLICATE_CLIENT_ORDER_ID = "duplicateClientOrderId"

    # Risk.
    INSUFFICIENT_MARGIN = "insufficientMargin"
    PRE_LIQUIDATION_SIZE_INCREASE = "preLiquidationSizeIncrease"
    PRE_LIQUIDATION_HEALTH_RATIO_DECREASE = "preLiquidationHealthRatioDecrease"
    OPEN_INTEREST_CAP_EXCEEDED = "openInterestCapExceeded"

    # Protocol vault.
    DEPOSIT_CAP_EXCEEDED = "depositCapExceeded"
    NON_POSITIVE_DEPOSIT_AMOUNT = "nonPositiveDepositAmount"
    NON_POSITIVE_WITHDRAWAL_SHARES = "nonPositiveWithdrawalShares"
    INSUFFICIENT_SHARES = "insufficientShares"
    INSUFFICIENT_VAULT_BALANCE = "insufficientVaultBalance"
    WITHDRAWAL_NOT_FOUND = "withdrawalNotFound"
    WITHDRAWAL_NOT_YET_MATURE = "withdrawalNotYetMature"
    INSUFFICIENT_VAULT_LIQUIDITY = "insufficientVaultLiquidity"
    VAULT_INSOLVENT = "vaultInsolvent"
    OPERATION_NOT_ALLOWED_FOR_VAULT = "operationNotAllowedForVault"


class ExchangeErrorView(Model):
    """The error object of every error response, result and frame."""

    code: str
    message: str
    data: Any


class ErrorDetails(Model):
    """An error about a transaction, or about a request when `hash`,
    `account` and `nonce` are all `None`."""

    hash: str | None
    account: str | None
    """The envelope account, not the signer."""
    nonce: int | None
    code: str
    message: str
    data: Any


class CalabiError(Exception):
    """Base class of the errors this package raises."""


class ApiError(CalabiError):
    """The server refused the request. For a transaction, nothing happened and
    its nonce is not used."""

    def __init__(
        self,
        details: ErrorDetails,
        *,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        self.details = details
        self.status = status
        """HTTP status. `None` for an outcome embedded in another response."""
        self.retry_after = retry_after
        """Seconds to wait before the next request, sent with `rateLimited`."""
        prefix = f"{status} " if status is not None else ""
        super().__init__(f"{prefix}{details.code} ({details.message})")

    @property
    def code(self) -> str:
        return self.details.code


class TransactionFailedError(CalabiError):
    """The transaction committed but its payload failed. Its nonce is used: a
    retry must be signed again with a new nonce."""

    def __init__(self, failed: FailedTransaction) -> None:
        self.failed = failed
        super().__init__(f"transaction {failed.hash} failed: {failed.error.code}")

    @property
    def code(self) -> str:
        return self.failed.error.code


class HttpStatusError(CalabiError):
    """A non-2xx answer without an error body: an unknown route, or a page
    from a proxy."""

    def __init__(self, status: int) -> None:
        self.status = status
        super().__init__(f"unexpected HTTP status {status}")
