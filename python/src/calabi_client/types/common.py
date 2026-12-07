"""Enums shared by payloads, REST responses and WebSocket frames. Their values
are the strings on the wire."""

from enum import StrEnum

#: The asset id of USDC, the only collateral.
USDC = 0


# The three enums below are also part of the signed bytes: BCS writes the
# position of the member, so the member order is fixed.


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"

    def opposite(self) -> "OrderSide":
        return OrderSide.SELL if self is OrderSide.BUY else OrderSide.BUY


class TimeInForce(StrEnum):
    GOOD_TIL_CANCELLED = "gtc"
    """Rests until filled or cancelled."""
    IMMEDIATE_OR_CANCEL = "ioc"
    """Fills what it can at once. The rest is cancelled."""
    POST_ONLY = "po"
    """Rests without taking liquidity. Rejected if it would cross."""


class MarginMode(StrEnum):
    CROSS = "cross"
    ISOLATED = "isolated"


class MarketType(StrEnum):
    PERPETUAL = "perpetual"


class MarketStatus(StrEnum):
    INITIALIZING = "initializing"
    ACTIVE = "active"
    PAUSED = "paused"
    POST_ONLY = "postOnly"
    """Accepts resting orders only."""
    CLOSED = "closed"
    TOMBSTONED = "tombstoned"

    def accepts_orders(self) -> bool:
        return self in (MarketStatus.ACTIVE, MarketStatus.POST_ONLY)


class TierLevel(StrEnum):
    TIER1 = "tier1"
    TIER2 = "tier2"
    TIER3 = "tier3"
    TIER4 = "tier4"
    TIER5 = "tier5"
    VIP1 = "vip1"
    VIP2 = "vip2"
    VIP3 = "vip3"


class AccountHealthStatus(StrEnum):
    HEALTHY = "healthy"
    AT_RISK = "atRisk"
    """No equity left for new exposure."""
    LIQUIDATABLE = "liquidatable"
    """Equity below the maintenance margin."""


class OrderKind(StrEnum):
    """The type of an open or historical order."""

    LIMIT = "limit"
    MARKET = "market"
    STOP_LOSS = "stopLoss"
    TAKE_PROFIT = "takeProfit"


class TriggerOrigin(StrEnum):
    """How a stop-loss or take-profit was placed."""

    STANDALONE = "standalone"
    """A `placeOrder` trigger order."""
    POSITION = "position"
    """A leg of `setPositionTpSl`."""
    BRACKET = "bracket"
    """A leg of `placeBracketOrder`."""


class OrderStatus(StrEnum):
    RESTING = "resting"
    PARTIALLY_FILLED = "partiallyFilled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    """Never open: it neither traded nor rested."""
    TRIGGER_PENDING = "triggerPending"
    """A stop-loss or take-profit waiting for its trigger price."""


class OrderRemovalReason(StrEnum):
    """Why an order closed or was rejected."""

    FILLED = "filled"
    CANCELLED = "cancelled"
    LIQUIDATION_CANCEL = "liquidationCancel"
    EXPIRED_MAKER = "expiredMaker"
    """The maker side of a self-match."""
    PO_WOULD_CROSS = "poWouldCross"
    IOC_REMAINDER = "iocRemainder"
    REDUCE_ONLY_STALE = "reduceOnlyStale"
    """A fill closed or flipped the position the order was sized against."""
    GHOST_ENTRY = "ghostEntry"
    INVALID_SIZE = "invalidSize"
    NO_LIQUIDITY = "noLiquidity"
    PRICE_THROUGH_MARK = "priceThroughMark"
    """The mark moved too far from the resting price."""
    TRIGGER_CANCELLED = "triggerCancelled"
    """A fired trigger order failed a placement check."""
    REPLACED = "replaced"
    """A position leg replaced by `setPositionTpSl`."""
    ENTRY_CLOSED = "entryClosed"
    """A bracket leg whose entry closed unfilled."""
    INSUFFICIENT_MARGIN = "insufficientMargin"


class FillLiquidity(StrEnum):
    MAKER = "maker"
    TAKER = "taker"


class FillDirection(StrEnum):
    """What a fill did to the position."""

    OPEN_LONG = "openLong"
    OPEN_SHORT = "openShort"
    CLOSE_LONG = "closeLong"
    CLOSE_SHORT = "closeShort"
    LONG_TO_SHORT = "longToShort"
    SHORT_TO_LONG = "shortToLong"


class LedgerEntryKind(StrEnum):
    """A balance movement other than trading and funding."""

    DEPOSIT = "deposit"
    TRANSFER_IN = "transferIn"
    TRANSFER_OUT = "transferOut"
    WITHDRAWAL = "withdrawal"
    ADL = "adl"
    VAULT_DEPOSIT = "vaultDeposit"
    VAULT_WITHDRAWAL = "vaultWithdrawal"
    VAULT_ALLOCATION_OUT = "vaultAllocationOut"
    VAULT_ALLOCATION_IN = "vaultAllocationIn"
    FEE_REVENUE = "feeRevenue"
    REFERRAL_REWARD = "referralReward"
    VAULT_TAKEOVER = "vaultTakeover"
    BACKSTOP_LOSS_COVER = "backstopLossCover"


class CandleResolution(StrEnum):
    ONE_MINUTE = "1m"
    FIVE_MINUTES = "5m"
    FIFTEEN_MINUTES = "15m"
    ONE_HOUR = "1h"
    FOUR_HOURS = "4h"
    ONE_DAY = "1d"


class PortfolioRange(StrEnum):
    ONE_DAY = "1d"
    ONE_WEEK = "1w"
    THIRTY_DAYS = "30d"
    ALL = "all"


class StrategyKind(StrEnum):
    """A strategy account of the protocol vault."""

    TREASURY_RESERVE = "treasuryReserve"
    MARKET_MAKING = "marketMaking"
    LIQUIDATION_BACKSTOP = "liquidationBackstop"
