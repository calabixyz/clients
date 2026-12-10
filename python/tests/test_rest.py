"""`RestClient` against a mock transport: the URL and query of every route, the
typed answer, and each kind of error."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import httpx
import pytest
from eth_account import Account
from helpers import fixture, fixture_bytes

from calabi_client import (
    ApiError,
    CandlesQuery,
    ChainId,
    ErrorCode,
    HistoryQuery,
    HttpStatusError,
    RestClient,
    SignedTransaction,
    Transaction,
    TransactionFailedError,
)
from calabi_client.tx import CancelOrders
from calabi_client.types import (
    AccountState,
    CandleResolution,
    CommittedTransaction,
    LedgerEntryKind,
    PlaceOrderResult,
)

T = TypeVar("T")

BASE = "https://api.example.test"
ACCOUNT = "0x276c57e99bc2cc04ebb73d055a489cec1b5859e6"
CHECKSUMMED = "0x276c57e99bC2Cc04EBb73d055A489cEC1b5859E6"
HASH = "0x" + "ab" * 32


class Server:
    """Answers every request with one canned response and keeps the requests."""

    def __init__(
        self, body: bytes = b"{}", status: int = 200, headers: dict[str, str] | None = None
    ) -> None:
        self.body = body
        self.status = status
        self.headers = headers or {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, content=self.body, headers=self.headers)

    @property
    def last(self) -> httpx.Request:
        return self.requests[-1]


def call(server: Server, method: Callable[[RestClient], Awaitable[T]]) -> T:
    async def run() -> T:
        http = httpx.AsyncClient(transport=httpx.MockTransport(server))
        async with RestClient(BASE, http=http) as client:
            return await method(client)

    return asyncio.run(run())


def signed_cancel() -> SignedTransaction:
    key = Account.create()
    return Transaction.new(key.address, CancelOrders.ids([1]), ChainId.TESTNET).sign(key)


GETS: list[tuple[str, Callable[[RestClient], Awaitable[Any]], str, dict[str, str]]] = [
    ("meta_response", lambda c: c.meta(), "/v1/meta", {}),
    ("markets_response", lambda c: c.markets(), "/v1/markets", {}),
    ("market_state", lambda c: c.market(3), "/v1/markets/3", {}),
    ("l2_book", lambda c: c.l2_book(1), "/v1/markets/1/l2Book", {}),
    ("l2_book", lambda c: c.l2_book(1, 5), "/v1/markets/1/l2Book", {"nlevels": "5"}),
    (
        "candles_response",
        lambda c: c.candles(
            2, CandlesQuery(resolution=CandleResolution("1h"), start_time=10, limit=50)
        ),
        "/v1/markets/2/candles",
        {"resolution": "1h", "startTime": "10", "limit": "50"},
    ),
    ("fees_response", lambda c: c.fees(), "/v1/fees", {}),
    ("fees_response", lambda c: c.fees(CHECKSUMMED), "/v1/fees", {"address": ACCOUNT}),
    ("account_state", lambda c: c.account(CHECKSUMMED), f"/v1/accounts/{ACCOUNT}", {}),
    ("signer_nonces", lambda c: c.nonces(ACCOUNT), f"/v1/accounts/{ACCOUNT}/nonces", {}),
    ("orders_response", lambda c: c.orders(ACCOUNT), f"/v1/accounts/{ACCOUNT}/orders", {}),
    (
        "fills_response",
        lambda c: c.fills(ACCOUNT, HistoryQuery(limit=2, end_time=99)),
        f"/v1/accounts/{ACCOUNT}/fills",
        {"limit": "2", "endTime": "99"},
    ),
    (
        "funding_response",
        lambda c: c.funding(ACCOUNT, HistoryQuery().page("abc")),
        f"/v1/accounts/{ACCOUNT}/funding",
        {"cursor": "abc"},
    ),
    ("ledger_response", lambda c: c.history(ACCOUNT), f"/v1/accounts/{ACCOUNT}/history", {}),
    (
        "ledger_response",
        lambda c: c.history(
            ACCOUNT, kinds=[LedgerEntryKind("deposit"), LedgerEntryKind("withdrawal")]
        ),
        f"/v1/accounts/{ACCOUNT}/history",
        {"kind": "deposit,withdrawal"},
    ),
]


@pytest.mark.parametrize(
    ("name", "method", "path", "query"), GETS, ids=[f"{g[2]}-{i}" for i, g in enumerate(GETS)]
)
def test_get_routes(
    name: str, method: Callable[[RestClient], Awaitable[Any]], path: str, query: dict[str, str]
) -> None:
    server = Server(fixture_bytes(name))
    result = call(server, method)
    request = server.last
    assert request.method == "GET"
    assert f"{request.url.scheme}://{request.url.host}" == BASE
    assert request.url.path == path
    assert dict(request.url.params) == query
    assert result is not None


def test_answers_are_typed() -> None:
    state = call(Server(fixture_bytes("account_state")), lambda c: c.account(ACCOUNT))
    assert isinstance(state, AccountState)
    assert state.address == fixture("account_state")["address"]


def test_invalid_addresses_are_refused_before_sending() -> None:
    server = Server()
    with pytest.raises(ValueError, match="address"):
        call(server, lambda c: c.account("0x1234"))
    # Mixed case must be a valid EIP-55 checksum.
    with pytest.raises(ValueError, match="checksum"):
        call(server, lambda c: c.account(CHECKSUMMED.replace("C", "c", 1)))
    assert server.requests == []


def test_base_url() -> None:
    assert RestClient("https://api.example.test/").base_url == BASE
    for url in ("api.example.test", "ftp://api.example.test", "https://"):
        with pytest.raises(ValueError, match="URL"):
            RestClient(url)


# ─── Transactions ────────────────────────────────────────────────────────────


def committed_outcome() -> dict[str, Any]:
    outcome: dict[str, Any] = next(
        item
        for item in fixture("transaction_results")
        if "placeOrder" in (item["details"].get("result") or {})
    )
    return outcome


def test_submit_posts_the_request_and_returns_the_result() -> None:
    signed = signed_cancel()
    server = Server(json.dumps(committed_outcome()).encode())
    committed = call(server, lambda c: c.submit(signed))
    assert server.last.method == "POST"
    assert server.last.url.path == "/v1/exchange"
    assert json.loads(server.last.content) == signed.to_json()
    assert isinstance(committed, CommittedTransaction)
    assert isinstance(committed.result, PlaceOrderResult)


def test_submit_failed_payload() -> None:
    failed = {
        "status": "failed",
        "details": {
            "hash": HASH,
            "account": ACCOUNT,
            "nonce": 5,
            "error": {
                "hash": HASH,
                "account": ACCOUNT,
                "nonce": 5,
                "code": "insufficientMargin",
                "message": "insufficient margin",
                "data": None,
            },
        },
    }
    server = Server(json.dumps(failed).encode())
    with pytest.raises(TransactionFailedError) as raised:
        call(server, lambda c: c.submit(signed_cancel()))
    assert raised.value.code == ErrorCode.INSUFFICIENT_MARGIN
    assert raised.value.failed.hash == HASH


@pytest.mark.parametrize(
    ("name", "status", "code"),
    [
        ("submit_err", 400, ErrorCode.INSUFFICIENT_MARGIN),
        ("submit_not_included", 504, ErrorCode.TRANSACTION_NOT_INCLUDED),
    ],
)
def test_submit_refused(name: str, status: int, code: ErrorCode) -> None:
    server = Server(fixture_bytes(name), status=status)
    with pytest.raises(ApiError) as raised:
        call(server, lambda c: c.submit(signed_cancel()))
    assert raised.value.code == code
    assert raised.value.status == status


# ─── Errors ──────────────────────────────────────────────────────────────────


def test_error_body_raises_api_error() -> None:
    server = Server(fixture_bytes("error_body"), status=404)
    with pytest.raises(ApiError) as raised:
        call(server, lambda c: c.market(99))
    assert raised.value.status == 404
    assert raised.value.code == ErrorCode.NOT_FOUND
    assert raised.value.retry_after is None


@pytest.mark.parametrize(
    ("headers", "seconds"),
    [
        ({"x-ratelimit-reset-ms": "1500"}, 1.5),
        ({"retry-after": "2"}, 2.0),
        ({"x-ratelimit-reset-ms": "250", "retry-after": "2"}, 0.25),
        ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
    ],
)
def test_rate_limited(headers: dict[str, str], seconds: float | None) -> None:
    body = json.dumps(
        {
            "status": "err",
            "details": {
                "hash": None,
                "account": None,
                "nonce": None,
                "code": "rateLimited",
                "message": "rate limited",
                "data": None,
            },
        }
    ).encode()
    server = Server(body, status=429, headers=headers)
    with pytest.raises(ApiError) as raised:
        call(server, lambda c: c.meta())
    assert raised.value.code == ErrorCode.RATE_LIMITED
    assert raised.value.retry_after == seconds


@pytest.mark.parametrize(("body", "status"), [(b"", 404), (b"", 405), (b"<html>", 502)])
def test_status_without_an_error_body(body: bytes, status: int) -> None:
    with pytest.raises(HttpStatusError) as raised:
        call(Server(body, status=status), lambda c: c.meta())
    assert raised.value.status == status
    with pytest.raises(HttpStatusError):
        call(Server(body, status=status), lambda c: c.submit(signed_cancel()))


def test_a_malformed_success_is_not_hidden() -> None:
    with pytest.raises(Exception, match="Expected"):
        call(Server(b'{"markets": 1}'), lambda c: c.meta())
