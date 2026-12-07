"""A client of the exchange REST API."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from types import TracebackType
from typing import Any, Self, TypeVar
from urllib.parse import quote

import httpx
import msgspec

from calabi_client.chain import MAINNET_REST_URL
from calabi_client.errors import (
    ApiError,
    CalabiError,
    ErrorDetails,
    HttpStatusError,
    TransactionFailedError,
)
from calabi_client.invite import InviteCodesRequest, InviteRedeemRequest
from calabi_client.model import Model
from calabi_client.tx.signing import SignedTransaction
from calabi_client.types.account import AccountState, SignerNonces, WhitelistStatus
from calabi_client.types.common import CandleResolution, LedgerEntryKind, PortfolioRange
from calabi_client.types.history import (
    FillsResponse,
    FundingResponse,
    LedgerResponse,
    OrdersResponse,
    PortfolioResponse,
)
from calabi_client.types.leaderboard import LeaderboardResponse
from calabi_client.types.market import (
    ApiVersionResponse,
    CandlesResponse,
    FeesResponse,
    L2Book,
    MarketsResponse,
    MarketState,
    MetaResponse,
)
from calabi_client.types.outcome import (
    CommittedTransaction,
    FailedTransaction,
    InviteRedeemResponse,
    outcome_from_json,
)
from calabi_client.types.referral import (
    InviteCodesResponse,
    InviteCodeView,
    RefereesResponse,
    ReferralCodeView,
    ReferralConfigView,
    ReferralSummary,
)
from calabi_client.types.vault import VaultAccountResponse, VaultResponse
from calabi_client.values import address

T = TypeVar("T")

#: Long enough for a transaction route, which waits up to about 10 s for the
#: outcome.
DEFAULT_TIMEOUT_SECONDS = 30.0

_HASH = re.compile(r"0x[0-9a-f]{64}")


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryQuery:
    """Pagination and time range of the history lists. Lists are newest first."""

    limit: int | None = None
    """1 to 1,000. The server's default is 100."""
    cursor: str | None = None
    """The previous page's `next_cursor`. Valid only for the same list,
    address and time range."""
    start_time: int | None = None
    """Unix ms, inclusive."""
    end_time: int | None = None
    """Unix ms, inclusive."""

    def page(self, cursor: str) -> HistoryQuery:
        """The same query for the page after `cursor`."""
        return replace(self, cursor=cursor)

    def params(self) -> dict[str, str]:
        return _params(
            limit=self.limit, cursor=self.cursor, startTime=self.start_time, endTime=self.end_time
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CandlesQuery:
    """The newest `limit` bars with an open time in the range, oldest first."""

    resolution: CandleResolution
    start_time: int | None = None
    """Earliest open time, unix ms, inclusive."""
    end_time: int | None = None
    """Latest open time, unix ms, inclusive."""
    limit: int | None = None
    """1 to 1,000. The server's default is 500."""

    def params(self) -> dict[str, str]:
        return _params(
            resolution=CandleResolution(self.resolution).value,
            startTime=self.start_time,
            endTime=self.end_time,
            limit=self.limit,
        )


class _ErrorEnvelope(Model):
    """Every error answer, except a bare 404 or 405."""

    status: str
    details: ErrorDetails


class RestClient:
    """A client of the exchange REST API.

    A refused request raises `ApiError` with the server's code. A transaction
    whose payload failed raises `TransactionFailedError`; its nonce is used.

    ```python
    async with RestClient() as client:
        meta = await client.meta()
    ```
    """

    def __init__(
        self,
        base_url: str = MAINNET_REST_URL,
        *,
        http: httpx.AsyncClient | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        """`base_url` is the API's origin, such as `https://api.calabi.xyz`."""
        url = httpx.URL(base_url)
        if url.scheme not in ("http", "https") or not url.host:
            raise ValueError(f"not an http(s) URL: {base_url!r}")
        self._base_url = base_url.rstrip("/")
        self._http = http if http is not None else httpx.AsyncClient(timeout=timeout)

    @property
    def base_url(self) -> str:
        return self._base_url

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # ─── Server ──────────────────────────────────────────────────────────────

    async def healthy(self) -> None:
        await self._get("/v1/-/healthy", {}, dict)

    async def api_version(self) -> int:
        response = await self._get("/v1/version", {}, ApiVersionResponse)
        return response.api_version

    # ─── Markets ─────────────────────────────────────────────────────────────

    async def meta(self) -> MetaResponse:
        return await self._get("/v1/meta", {}, MetaResponse)

    async def markets(self) -> MarketsResponse:
        return await self._get("/v1/markets", {}, MarketsResponse)

    async def market(self, market_id: int) -> MarketState:
        return await self._get(f"/v1/markets/{int(market_id)}", {}, MarketState)

    async def l2_book(self, market_id: int, nlevels: int | None = None) -> L2Book:
        """`nlevels` is 1 to 10; the server's default is 10."""
        return await self._get(
            f"/v1/markets/{int(market_id)}/l2Book", _params(nlevels=nlevels), L2Book
        )

    async def candles(self, market_id: int, query: CandlesQuery) -> CandlesResponse:
        return await self._get(
            f"/v1/markets/{int(market_id)}/candles", query.params(), CandlesResponse
        )

    async def fees(self, account: str | None = None) -> FeesResponse:
        """The fee tiers, and with `account` the tier that account trades at."""
        params = _params(address=None if account is None else address(account))
        return await self._get("/v1/fees", params, FeesResponse)

    # ─── Accounts ────────────────────────────────────────────────────────────

    async def account(self, account: str) -> AccountState:
        return await self._get(f"/v1/accounts/{address(account)}", {}, AccountState)

    async def whitelisted(self, account: str) -> WhitelistStatus:
        return await self._get(f"/v1/accounts/{address(account)}/whitelisted", {}, WhitelistStatus)

    async def nonces(self, signer: str) -> SignerNonces:
        """The highest nonce `signer` used. Nonces are per signer, not per account."""
        return await self._get(f"/v1/accounts/{address(signer)}/nonces", {}, SignerNonces)

    async def orders(self, account: str, query: HistoryQuery | None = None) -> OrdersResponse:
        return await self._history(account, "orders", query, OrdersResponse)

    async def fills(self, account: str, query: HistoryQuery | None = None) -> FillsResponse:
        return await self._history(account, "fills", query, FillsResponse)

    async def funding(self, account: str, query: HistoryQuery | None = None) -> FundingResponse:
        return await self._history(account, "funding", query, FundingResponse)

    async def history(
        self,
        account: str,
        query: HistoryQuery | None = None,
        kinds: Sequence[LedgerEntryKind] = (),
    ) -> LedgerResponse:
        """The account's ledger. An empty `kinds` lists every kind."""
        params = (query or HistoryQuery()).params()
        if kinds:
            params["kind"] = ",".join(LedgerEntryKind(kind).value for kind in kinds)
        return await self._get(f"/v1/accounts/{address(account)}/history", params, LedgerResponse)

    async def portfolio(self, account: str, range: PortfolioRange) -> PortfolioResponse:
        """One account's equity over `range`. A master address does not include
        its subaccounts."""
        return await self._get(
            f"/v1/accounts/{address(account)}/portfolio",
            {"range": PortfolioRange(range).value},
            PortfolioResponse,
        )

    # ─── Referrals and invites ───────────────────────────────────────────────

    async def referral(self, account: str) -> ReferralSummary:
        return await self._get(f"/v1/accounts/{address(account)}/referral", {}, ReferralSummary)

    async def referees(self, account: str, query: HistoryQuery | None = None) -> RefereesResponse:
        return await self._history(account, "referees", query, RefereesResponse)

    async def referral_config(self) -> ReferralConfigView:
        return await self._get("/v1/referral/config", {}, ReferralConfigView)

    async def referral_code(self, code: str) -> ReferralCodeView:
        """`code` is sent as given: drop a leading `@` and lowercase it first."""
        return await self._get(f"/v1/referral/codes/{quote(code, safe='')}", {}, ReferralCodeView)

    async def invite_code(self, code: str) -> InviteCodeView:
        return await self._get(f"/v1/invite-codes/{quote(code, safe='')}", {}, InviteCodeView)

    async def invite_codes(self, request: InviteCodesRequest) -> InviteCodesResponse:
        """Lists, creates or cancels the wallet's invite codes, by the request's
        action."""
        return await self._post(
            f"/v1/invite-codes/{request.action.value}", request.to_json(), InviteCodesResponse
        )

    async def redeem_invite(
        self, code: str, registration: SignedTransaction
    ) -> InviteRedeemResponse:
        """Joins with a referral or invite code. `registration` is the new
        wallet's own signed `RegisterTradingKey`."""
        body = InviteRedeemRequest(code=code, registration=registration).to_json()
        response = await self._http.post(self._url("/v1/invite/redeem"), json=body)
        data = _read(response, dict)
        return InviteRedeemResponse.from_json(data)

    # ─── Vault ───────────────────────────────────────────────────────────────

    async def vault(self) -> VaultResponse:
        return await self._get("/v1/vault", {}, VaultResponse)

    async def vault_account(self, account: str) -> VaultAccountResponse:
        return await self._get(f"/v1/vault/accounts/{address(account)}", {}, VaultAccountResponse)

    # ─── Leaderboard ─────────────────────────────────────────────────────────

    async def leaderboard(self, start_time: int | None = None) -> LeaderboardResponse:
        """The wallets with a fill at or after `start_time` (unix ms), highest
        PnL first. `None`: from the first block. The server keeps each answer
        for 30 seconds."""
        return await self._get(
            "/v1/leaderboard", _params(startTime=start_time), LeaderboardResponse
        )

    # ─── Transactions ────────────────────────────────────────────────────────

    async def submit(self, transaction: SignedTransaction) -> CommittedTransaction:
        """Submits a transaction and waits for its final outcome (at most about
        10 s).

        On `ErrorCode.TRANSACTION_NOT_INCLUDED` the transaction can still
        execute until it expires: submit the same `SignedTransaction` again to
        learn its outcome.
        """
        response = await self._http.post(self._url("/v1/exchange"), json=transaction.to_json())
        return _read_outcome(response)

    async def transaction(self, hash: str) -> CommittedTransaction:
        """The outcome of a transaction by hash, as `submit` answers it."""
        if not isinstance(hash, str) or not _HASH.fullmatch(hash.lower()):
            raise ValueError("a transaction hash is 0x and 64 hex digits")
        response = await self._http.get(self._url(f"/v1/transactions/{hash.lower()}"))
        return _read_outcome(response)

    # ─── Plumbing ────────────────────────────────────────────────────────────

    def _url(self, path: str) -> str:
        return self._base_url + path

    async def _get(self, path: str, params: dict[str, str], cls: type[T]) -> T:
        response = await self._http.get(self._url(path), params=params)
        return _read(response, cls)

    async def _post(self, path: str, body: dict[str, Any], cls: type[T]) -> T:
        response = await self._http.post(self._url(path), json=body)
        return _read(response, cls)

    async def _history(
        self, account: str, route: str, query: HistoryQuery | None, cls: type[T]
    ) -> T:
        params = (query or HistoryQuery()).params()
        return await self._get(f"/v1/accounts/{address(account)}/{route}", params, cls)


def _params(**values: object) -> dict[str, str]:
    """Query parameters without the unset ones: the server refuses unknown and
    empty parameters."""
    return {name: str(value) for name, value in values.items() if value is not None}


def _retry_after(response: httpx.Response) -> float | None:
    """`X-RateLimit-Reset-Ms`, or `Retry-After` in whole seconds."""
    for header, scale in (("x-ratelimit-reset-ms", 1000.0), ("retry-after", 1.0)):
        value = response.headers.get(header)
        if value is not None and value.isdigit():
            return int(value) / scale
    return None


def _error(response: httpx.Response) -> CalabiError:
    try:
        envelope = msgspec.json.decode(response.content, type=_ErrorEnvelope)
    except msgspec.DecodeError:
        return HttpStatusError(response.status_code)
    return ApiError(
        envelope.details, status=response.status_code, retry_after=_retry_after(response)
    )


def _read(response: httpx.Response, cls: type[T]) -> T:
    if response.is_success:
        return msgspec.json.decode(response.content, type=cls)
    raise _error(response)


def _read_outcome(response: httpx.Response) -> CommittedTransaction:
    """The transaction routes answer an outcome with every status."""
    try:
        outcome = outcome_from_json(msgspec.json.decode(response.content))
    except (msgspec.DecodeError, msgspec.ValidationError, ValueError, KeyError, TypeError):
        if response.is_success:
            raise
        raise HttpStatusError(response.status_code) from None
    if isinstance(outcome, CommittedTransaction):
        return outcome
    if isinstance(outcome, FailedTransaction):
        raise TransactionFailedError(outcome)
    raise ApiError(outcome, status=response.status_code, retry_after=_retry_after(response))
