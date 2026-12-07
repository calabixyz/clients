"""Every fixture in `testdata/fixtures/` is a golden JSON file of the server.
Each one must decode, and encode back to the same JSON: a field the client
types lack shows up as a difference."""

import json
import re
from pathlib import Path
from typing import Any

import msgspec
import pytest
from eth_account import Account
from helpers import TESTDATA, fixture, fixture_bytes

from calabi_client import ChainId, ErrorCode, ErrorDetails, ExchangeErrorView, SignedTransaction
from calabi_client.invite import (
    InviteCodeAction,
    InviteCodesRequest,
    InviteRedeemRequest,
    request_message,
)
from calabi_client.types import (
    AccountState,
    ApiVersionResponse,
    CandleBar,
    CandleSnapshot,
    CandlesResponse,
    CommittedTransaction,
    FeesResponse,
    FeeTierView,
    FillsResponse,
    FillView,
    FundingPaymentView,
    FundingResponse,
    InviteCodesResponse,
    InviteCodeView,
    InviteRedeemResponse,
    L2Book,
    LeaderboardResponse,
    LedgerResponse,
    MarketConfig,
    MarketsResponse,
    MarketState,
    MetaResponse,
    OrderHistoryEntry,
    OrdersResponse,
    OrderView,
    PortfolioRange,
    PortfolioResponse,
    PositionView,
    RefereesResponse,
    ReferralCodeView,
    ReferralConfigView,
    ReferralSummary,
    SignerNonces,
    VaultAccountResponse,
    VaultResponse,
    WhitelistStatus,
    outcome_from_json,
    outcome_to_json,
)
from calabi_client.ws import (
    AccountFrame,
    AccountStateFrame,
    ClientMessage,
    FillUpdate,
    L2BookSubscription,
    OrderUpdateStatus,
    Stream,
    Subscription,
    Topic,
    decode_server_message,
    encode_client_message,
)


def load(name: str) -> Any:
    return fixture(name)


def round_trip(name: str, cls: Any) -> Any:
    """Decodes the fixture's bytes as `cls`, as the clients do, and checks that
    it encodes back to the same JSON."""
    expected = load(name)
    value = msgspec.json.decode(fixture_bytes(name), type=cls)
    assert json.loads(msgspec.json.encode(value)) == expected, name
    return value


REST_RESPONSES: list[tuple[str, Any]] = [
    ("api_version_response", ApiVersionResponse),
    ("meta_response", MetaResponse),
    ("market_config", MarketConfig),
    ("fee_tier", FeeTierView),
    ("markets_response", MarketsResponse),
    ("market_state", MarketState),
    ("l2_book", L2Book),
    ("candles_response", CandlesResponse),
    ("candle_bar", CandleBar),
    ("fees_response", FeesResponse),
    ("account_state", AccountState),
    ("position_view", PositionView),
    ("order_view", OrderView),
    ("whitelist_status", WhitelistStatus),
    ("signer_nonces", SignerNonces),
    ("signer_nonces_empty", SignerNonces),
    ("orders_response", OrdersResponse),
    ("order_history_entry", OrderHistoryEntry),
    ("fills_response", FillsResponse),
    ("fill_view", FillView),
    ("funding_response", FundingResponse),
    ("funding_payment_view", FundingPaymentView),
    ("ledger_response", LedgerResponse),
    ("portfolio_response", PortfolioResponse),
    ("portfolio_response_no_account", PortfolioResponse),
    ("portfolio_ranges", list[PortfolioRange]),
    ("referral_config", ReferralConfigView),
    ("referral_code", ReferralCodeView),
    ("referral_summary", ReferralSummary),
    ("referees_response", RefereesResponse),
    ("invite_code", InviteCodeView),
    ("invite_codes_response", InviteCodesResponse),
    ("vault_response", VaultResponse),
    ("vault_account_response", VaultAccountResponse),
    ("leaderboard_response", LeaderboardResponse),
]


@pytest.mark.parametrize(("name", "cls"), REST_RESPONSES, ids=[n for n, _ in REST_RESPONSES])
def test_rest_responses(name: str, cls: Any) -> None:
    round_trip(name, cls)


def test_models_are_immutable() -> None:
    state = round_trip("account_state", AccountState)
    with pytest.raises(AttributeError):
        state.address = "0x0"


def test_unknown_fields_are_ignored() -> None:
    """A newer server may add fields; an older client still reads the answer."""
    data = load("whitelist_status") | {"addedLater": 1}
    value = msgspec.json.decode(json.dumps(data), type=WhitelistStatus)
    assert value.whitelisted == load("whitelist_status")["whitelisted"]


def test_invite_redeem_response() -> None:
    expected = load("invite_redeem_response")
    response = InviteRedeemResponse.from_json(expected)
    assert response.to_json() == expected


def test_transaction_outcomes() -> None:
    outcomes = [outcome_from_json(item) for item in load("transaction_results")]
    assert all(isinstance(outcome, CommittedTransaction) for outcome in outcomes)
    assert [outcome_to_json(outcome) for outcome in outcomes] == load("transaction_results")

    submit_err = outcome_from_json(load("submit_err"))
    assert isinstance(submit_err, ErrorDetails)
    assert submit_err.hash is not None
    assert outcome_to_json(submit_err) == load("submit_err")

    not_included = outcome_from_json(load("submit_not_included"))
    assert isinstance(not_included, ErrorDetails)
    assert not_included.code == ErrorCode.TRANSACTION_NOT_INCLUDED
    assert outcome_to_json(not_included) == load("submit_not_included")


def test_every_result_type_is_in_the_fixtures() -> None:
    from calabi_client.types import RESULT_TYPES

    tags = {
        next(iter(item["details"]["result"]))
        for item in load("transaction_results")
        if item["details"].get("result") is not None
    }
    # `takerQueued` is an answer of the submit route only.
    assert tags | {"takerQueued"} == set(RESULT_TYPES)


def test_error_codes_are_the_servers() -> None:
    details = round_trip("error_codes", list[ErrorDetails])
    errors = round_trip("exchange_errors", list[ExchangeErrorView])
    codes = {d.code for d in details} | {e.code for e in errors}
    assert codes == {code.value for code in ErrorCode}
    round_trip("error_body", dict[str, Any])


def test_requests_encode_as_the_server_expects() -> None:
    requests = [SignedTransaction.from_json(item) for item in load("transaction_requests")]
    assert len(requests) == 21, "one request per user payload"
    assert [r.to_json() for r in requests] == load("transaction_requests")
    assert [r.transaction.payload.INDEX for r in requests] == list(range(21))

    redeem = InviteRedeemRequest.from_json(load("invite_redeem_request"))
    assert redeem.to_json() == load("invite_redeem_request")

    for name in ("ws_client_subscribe", "ws_client_unsubscribe", "ws_client_ping"):
        message = msgspec.json.decode(fixture_bytes(name), type=ClientMessage)
        assert json.loads(encode_client_message(message)) == load(name), name
    round_trip("ws_subscriptions", list[Subscription])


def test_invite_codes_request_encodes_as_the_server_expects() -> None:
    # The fixture's signature is a placeholder; only the field layout is checked.
    expected = load("invite_codes_request")
    key = Account.create()
    request = InviteCodesRequest.sign(
        key,
        InviteCodeAction.CANCEL,
        expected["wallet"],
        ChainId.MAINNET,
        code=expected["code"],
        issued_at=expected["issuedAt"],
    )
    encoded = request.to_json()
    encoded["signature"] = expected["signature"]
    assert encoded == expected
    assert request.signer(ChainId.MAINNET) == key.address.lower()
    assert request.signer(ChainId.TESTNET) != key.address.lower()
    assert request_message(
        InviteCodeAction.CANCEL, expected["wallet"], expected["code"], ChainId.MAINNET, 1
    ) == (
        "Calabi invite codes\n"
        "Action: cancel\n"
        f"Wallet: {expected['wallet']}\n"
        f"Code: {expected['code']}\n"
        "Chain: 1\n"
        "Issued: 1"
    )


def test_invite_codes_request_names_a_code_only_to_cancel() -> None:
    key = Account.create()
    wallet = key.address
    with pytest.raises(ValueError, match="cancel"):
        InviteCodesRequest.sign(key, InviteCodeAction.CANCEL, wallet, ChainId.MAINNET)
    for action in (InviteCodeAction.LIST, InviteCodeAction.CREATE):
        with pytest.raises(ValueError, match="cancel"):
            InviteCodesRequest.sign(key, action, wallet, ChainId.MAINNET, code="K7Q2-MX9P")
        request = InviteCodesRequest.sign(key, action, wallet, ChainId.MAINNET)
        assert request.to_json()["code"] is None


def test_account_frames() -> None:
    frames = round_trip("ws_account_frames", list[AccountFrame])
    assert isinstance(frames[0], AccountStateFrame)
    round_trip("ws_order_update_statuses", list[OrderUpdateStatus])


@pytest.mark.parametrize(
    "name",
    [
        "ws_server_connected",
        "ws_server_subscribed",
        "ws_server_unsubscribed",
        "ws_server_pong",
        "ws_server_error",
        "ws_server_rate_limited",
        "ws_server_subscription_error",
        "ws_server_resync",
        "ws_stream_markets",
        "ws_stream_l2_book",
        "ws_stream_candle_snapshot",
        "ws_stream_account",
    ],
)
def test_server_messages(name: str) -> None:
    message = decode_server_message(fixture_bytes(name))
    assert json.loads(msgspec.json.encode(message)) == load(name)


@pytest.mark.parametrize(
    ("name", "cls"),
    [
        ("ws_stream_markets", MarketsResponse),
        ("ws_stream_l2_book", L2Book),
        ("ws_stream_candle_snapshot", CandleSnapshot),
        ("ws_stream_account", FillUpdate),
    ],
)
def test_stream_frames_are_typed_by_topic(name: str, cls: type) -> None:
    message = decode_server_message(fixture_bytes(name))
    assert isinstance(message, Stream)
    assert isinstance(message.data, cls)


def test_topics_match_subscriptions() -> None:
    subscriptions = msgspec.json.decode(fixture_bytes("ws_subscriptions"), type=list[Subscription])
    for subscription in subscriptions:
        topic = subscription.topic()
        assert Topic.parse(str(topic)) == topic
    assert str(L2BookSubscription(market_id=1, nlevels=None).topic()) == "l2Book::1::10"


@pytest.mark.parametrize(
    "text",
    ["", "markets::1", "market", "market::x", "l2Book::1", "candle::1::2m", "account::0x12", "x"],
)
def test_unknown_topics_are_refused(text: str) -> None:
    with pytest.raises(ValueError, match="topic"):
        Topic.parse(text)


def test_every_fixture_is_tested() -> None:
    """Each fixture is named in this file."""
    names = {path.stem for path in (TESTDATA / "fixtures").glob("*.json")}
    named = set(re.findall(r'"(\w+)"', Path(__file__).read_text()))
    assert names - named == set()
