from __future__ import annotations

from decimal import Decimal

from calabi_client.model import Model


class ReferralConfigView(Model):
    """`GET /v1/referral/config`: the referral and invite rules in force."""

    invite_mode: bool
    reward_rate: Decimal
    """The referrer's share of each positive fee its referee pays."""
    reward_volume_cap_usdc: Decimal | None
    """Referee volume that earns a reward. `None` is no cap."""
    referee_discount_rate: Decimal
    referee_discount_volume_usdc: Decimal
    invite_volume_usdc: Decimal
    """Lifetime volume that earns one seat."""


class ReferralCodeView(Model):
    """`GET /v1/referral/codes/{code}`."""

    code: str
    owner: str
    """The referrer a wallet joining with this code gets."""
    seats_left: int
    """`0` means a join with this code fails."""


class InviteCodeView(Model):
    """`GET /v1/invite-codes/{code}`."""

    code: str
    creator: str
    used: bool
    usable: bool
    """Whether a new wallet can join with it now."""


class RefereeDiscount(Model):
    """A referred wallet's fee discount."""

    rate: Decimal
    volume_cap: Decimal
    volume_used: Decimal


class InviteSeats(Model):
    earned: int
    granted: int
    joined: int
    codes: int
    """Seats set aside by unused invite codes."""
    free: int


class ReferralSummary(Model):
    """`GET /v1/accounts/{address}/referral`."""

    address: str
    code: str | None
    referrer: str | None
    referee_discount: RefereeDiscount | None
    lifetime_volume: Decimal
    seats: InviteSeats
    volume_to_next_seat_usdc: Decimal
    reward_rate: Decimal
    referred_count: int
    rewards_total: Decimal
    unclaimed_rewards: Decimal
    """What `claimReferralRewards` moves to the master account."""


class RefereeView(Model):
    address: str
    bound_at: int
    fees_paid: Decimal
    rewards: Decimal


class RefereesResponse(Model):
    """`GET /v1/accounts/{address}/referees`."""

    referees: list[RefereeView]
    next_cursor: str | None


class OwnInviteCode(Model):
    code: str
    created_at: int


class InviteCodesResponse(Model):
    """The answer to every invite-code request."""

    codes: list[OwnInviteCode]
    """The wallet's unused codes."""
    seats: InviteSeats
    created: str | None
    """The code a `create` made."""
