"""Input checks: the values a caller most often gets wrong are refused before
anything is signed."""

import dataclasses
import threading
from decimal import Decimal
from typing import Any

import pytest
from calabi_bcs import Serializer, decode
from eth_account import Account

from calabi_client import ChainId, SignedTransaction, Transaction
from calabi_client.tx import (
    DEFAULT_EXPIRY_MS,
    DEFAULT_SIGNATURE_CHAIN_ID,
    PAYLOADS,
    BindReferrer,
    CancelOrders,
    ClaimReferralRewards,
    OrderRequest,
    PlaceOrder,
    RegisterTradingKey,
    RenameTradingKey,
    RequestWithdrawal,
    RevokeTradingKey,
    SetReferralCode,
    SigningScheme,
    Transfer,
    VaultDeposit,
    VaultRequestWithdraw,
    next_nonce,
    payload_from_json,
)
from calabi_client.tx.nonce import unix_ms
from calabi_client.types import OrderSide
from calabi_client.values import address, decimal, decimal_text

ACCOUNT = "0x276c57e99bc2cc04ebb73d055a489cec1b5859e6"
CHECKSUMMED = "0x276c57e99bC2Cc04EBb73d055A489cEC1b5859E6"

# ─── Decimals ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("value", [0.5, 1.0, True, False])
def test_float_and_bool_are_not_decimals(value: Any) -> None:
    with pytest.raises(TypeError, match="use Decimal or str"):
        decimal(value)
    with pytest.raises(TypeError, match="use Decimal or str"):
        VaultDeposit(amount=value)


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity", "-0", "-0.00"])
def test_non_finite_and_negative_zero_are_refused(value: str) -> None:
    with pytest.raises(ValueError, match="decimal"):
        decimal(value)
    with pytest.raises(ValueError, match="decimal"):
        decimal(Decimal(value))


@pytest.mark.parametrize("value", ["", "abc", "1,5", "0x10", None, [1]])
def test_non_decimals_are_refused(value: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        decimal(value)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ("0.50", "0.50"),
        ("0.5", "0.5"),
        (Decimal("1E+3"), "1000"),
        (Decimal("1E-7"), "0.0000001"),
        (25, "25"),
        ("-25.5", "-25.5"),
        ("0", "0"),
        ("0.000", "0.000"),
    ],
)
def test_decimals_keep_their_text(value: Any, text: str) -> None:
    assert decimal_text(decimal(value)) == text


def test_bcs_decimals_must_be_plain() -> None:
    """A signed decimal is the digits as written. Exponent notation never
    comes from the chain, so it is refused on decode."""
    for text in ("1E+3", "1e3", " 1", "+1", "NaN"):
        serializer = Serializer()
        serializer.str(text)
        with pytest.raises(ValueError, match="decimal"):
            decode(VaultDeposit, serializer.output())


# ─── Addresses ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("value", [ACCOUNT, ACCOUNT.upper().replace("0X", "0x"), CHECKSUMMED])
def test_addresses_are_kept_lowercase(value: str) -> None:
    assert address(value) == ACCOUNT


@pytest.mark.parametrize(
    "value",
    [
        CHECKSUMMED.replace("C", "c", 1),
        ACCOUNT[:-1],
        ACCOUNT + "0",
        ACCOUNT[2:],
        "0X" + ACCOUNT[2:],
        "0x" + "g" * 40,
        "",
    ],
)
def test_bad_addresses_are_refused(value: str) -> None:
    with pytest.raises(ValueError, match="address"):
        address(value)


def test_an_address_is_a_string() -> None:
    with pytest.raises(TypeError):
        address(bytes(20))  # type: ignore[arg-type]


# ─── Payloads ────────────────────────────────────────────────────────────────


def test_integers_must_fit_a_u64() -> None:
    for bad in (-1, 2**64):
        with pytest.raises(ValueError, match="u64"):
            CancelOrders.ids([bad])
    for wrong_type in (True, 1.0, "1"):
        with pytest.raises(TypeError):
            CancelOrders.ids([wrong_type])  # type: ignore[list-item]
    assert CancelOrders.ids([0, 2**64 - 1]).order_ids == (0, 2**64 - 1)


def test_enum_fields_are_checked() -> None:
    with pytest.raises(ValueError, match="long"):
        OrderRequest.limit(1, "long", "1", "1")
    assert OrderRequest.limit(1, "sell", "1", "1").side is OrderSide.SELL


def test_payloads_are_immutable() -> None:
    deposit = VaultDeposit(amount=Decimal(1))
    with pytest.raises(dataclasses.FrozenInstanceError):
        deposit.amount = Decimal(2)  # type: ignore[misc]


@pytest.mark.parametrize(
    "data",
    [
        {"vaultDeposit": {"amount": "1", "extra": 1}},
        {"vaultDeposit": {}},
        {"vaultDeposit": {"amount": 1.5}},
        {"vaultDeposit": {"amount": "1"}, "transfer": {}},
        {"unknownPayload": {}},
        {"cancelOrders": {"orderIds": [1], "cancelAll": False}},
        [],
    ],
)
def test_payload_json_is_strict(data: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        payload_from_json(data)


def test_cancel_all_may_be_omitted() -> None:
    payload = payload_from_json({"cancelOrders": {"orderIds": [5], "marketId": None}})
    assert payload == CancelOrders.ids([5])


def test_vault_withdraw_of_everything() -> None:
    with pytest.raises(ValueError, match="None"):
        VaultRequestWithdraw(amount=Decimal(0))
    assert VaultRequestWithdraw.from_json({"amount": None}) == VaultRequestWithdraw(amount=None)
    for text, valid in (("0", True), ("0.0", False), ("0.00", False)):
        serializer = Serializer()
        serializer.str(text)
        if valid:
            decoded = decode(VaultRequestWithdraw, serializer.output())
            assert decoded.amount is None
        else:
            with pytest.raises(ValueError, match='"0"'):
                decode(VaultRequestWithdraw, serializer.output())


def test_referral_code_text() -> None:
    assert SetReferralCode.from_text(" @Alice ") == SetReferralCode(code="alice")
    # The plain constructor signs the code as given.
    assert SetReferralCode(code="Alice").code == "Alice"


def test_eip712_payloads_default_to_chain_id_zero() -> None:
    assert DEFAULT_SIGNATURE_CHAIN_ID == 0
    defaults: list[
        Transfer
        | RequestWithdrawal
        | RegisterTradingKey
        | RevokeTradingKey
        | RenameTradingKey
        | BindReferrer
        | ClaimReferralRewards
    ] = [
        Transfer(from_=ACCOUNT, to=ACCOUNT, amount=Decimal(1)),
        RequestWithdrawal(amount=Decimal(1)),
        RegisterTradingKey(account=ACCOUNT, trading_key=ACCOUNT, name="bot"),
        RevokeTradingKey(account=ACCOUNT, trading_key=ACCOUNT),
        RenameTradingKey(account=ACCOUNT, trading_key=ACCOUNT, name="bot"),
        BindReferrer(referrer=ACCOUNT),
        ClaimReferralRewards(),
    ]
    assert sorted(type(p).__name__ for p in defaults) == sorted(
        cls.__name__ for cls in PAYLOADS if cls.SCHEME is SigningScheme.EIP712
    )
    for payload in defaults:
        assert payload.signature_chain_id == 0
        typed = Transaction(
            account=ACCOUNT, nonce=1, expires_at=2, chain_id=ChainId.MAINNET, payload=payload
        ).typed_data()
        assert typed is not None
        assert typed["domain"]["chainId"] == 0


# ─── Envelope ────────────────────────────────────────────────────────────────


def test_envelope_fields_are_checked() -> None:
    deposit = VaultDeposit(amount=Decimal(1))
    good: dict[str, Any] = {
        "account": ACCOUNT,
        "nonce": 1,
        "expires_at": 2,
        "chain_id": ChainId.MAINNET,
        "payload": deposit,
    }
    Transaction(**good)
    for field, bad, error in (
        ("account", "0x12", ValueError),
        ("nonce", -1, ValueError),
        ("nonce", True, TypeError),
        ("expires_at", 2**64, ValueError),
        ("chain_id", 2, ValueError),
        ("payload", {"vaultDeposit": {"amount": "1"}}, TypeError),
    ):
        with pytest.raises(error):
            Transaction(**(good | {field: bad}))


def test_new_transactions_expire_soon() -> None:
    before = unix_ms()
    transaction = Transaction.new(ACCOUNT, VaultDeposit(amount=Decimal(1)), ChainId.MAINNET)
    after = unix_ms()
    assert before + DEFAULT_EXPIRY_MS <= transaction.expires_at <= after + DEFAULT_EXPIRY_MS
    assert transaction.nonce >= before


def test_signatures_are_65_bytes() -> None:
    transaction = Transaction.new(ACCOUNT, VaultDeposit(amount=Decimal(1)), ChainId.MAINNET)
    for size in (0, 64, 66):
        with pytest.raises(ValueError, match="65"):
            transaction.with_signature(bytes(size))
    key = Account.create()
    signed = transaction.sign(key)
    assert len(signed.signature) == 65
    request = signed.to_json()
    with pytest.raises(ValueError, match="0x"):
        SignedTransaction.from_json(request | {"signature": request["signature"][2:]})
    with pytest.raises(ValueError, match="keys"):
        SignedTransaction.from_json(request | {"extra": 1})


def test_a_trading_key_signs_for_its_owner() -> None:
    """The signer is recovered from the signature, not read from the account."""
    key = Account.create()
    signed = Transaction.new(
        ACCOUNT, PlaceOrder.single(OrderRequest.market(1, "buy", "1", "0.01")), ChainId.MAINNET
    ).sign(key)
    assert signed.signer() == key.address.lower()
    assert signed.signer() != ACCOUNT


# ─── Nonces ──────────────────────────────────────────────────────────────────


def test_nonces_increase_across_threads() -> None:
    nonces: list[int] = []
    lock = threading.Lock()

    def take() -> None:
        local = [next_nonce() for _ in range(2_000)]
        assert local == sorted(local)
        with lock:
            nonces.extend(local)

    threads = [threading.Thread(target=take) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(set(nonces)) == len(nonces) == 16_000
