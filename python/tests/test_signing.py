"""Signed bytes and digests against the chain's golden vectors
(`testdata/vectors/chain_goldens.json`): one sample of every payload in one
fixed envelope. A failure means the encoding changed: fix the encoding, never
the vector."""

from decimal import Decimal
from typing import Any

import pytest
from calabi_bcs import BcsError
from eth_account import Account
from helpers import vectors

from calabi_client import ChainId, Transaction
from calabi_client.tx import (
    PAYLOADS,
    AdjustIsolatedMargin,
    CancelByCloid,
    CancelOrders,
    CreateSubaccount,
    ModifyOrderSize,
    OrderRequest,
    Payload,
    PlaceBracketOrder,
    PlaceOrder,
    RegisterTradingKey,
    RenameTradingKey,
    RequestWithdrawal,
    RevokeTradingKey,
    SetLeverage,
    SetMarginMode,
    SetPositionTpSl,
    SigningScheme,
    Transfer,
    Trigger,
    payload_from_json,
    payload_to_json,
)
from calabi_client.types import MarginMode, OrderSide

ACCOUNT = "0x276c57e99bc2cc04ebb73d055a489cec1b5859e6"
OTHER = "0x40311e55f7770cc1de7330f7345ea87dac6d6ca8"
TRADING_KEY = "0x8556b912b6430735c890dd9f78fd9e2604175774"
NONCE = 1_760_100_000_123
EXPIRES_AT = 1_760_100_030_123
#: The `signatureChainId` the chain's golden vectors were signed with.
SIGNATURE_CHAIN_ID = 42161


def samples() -> list[tuple[str, Payload]]:
    return [
        (
            "PlaceOrder",
            PlaceOrder(
                orders=(
                    OrderRequest.limit(1, OrderSide.BUY, "0.5", "63900")
                    .post_only()
                    .with_client_order_id(42),
                    OrderRequest.limit(1, OrderSide.SELL, "0.5", "64100").post_only(),
                )
            ),
        ),
        ("ModifyOrderSize", ModifyOrderSize(order_id=9137, size=Decimal("0.25"))),
        ("CancelOrders", CancelOrders.ids([9137, 9138])),
        ("CancelByCloid", CancelByCloid(client_order_ids=(42, 43))),
        (
            "SetPositionTpSl",
            SetPositionTpSl(
                market_id=1,
                take_profit=Trigger.market("70000", "0.01"),
                stop_loss=Trigger.limit("60000", "59500"),
            ),
        ),
        (
            "PlaceBracketOrder",
            PlaceBracketOrder(
                order=OrderRequest.limit(1, OrderSide.BUY, "0.5", "64000").with_client_order_id(43),
                take_profit=Trigger.limit("70000", "70100"),
                stop_loss=None,
            ),
        ),
        (
            "AdjustIsolatedMargin",
            AdjustIsolatedMargin(account=ACCOUNT, market_id=1, amount=Decimal("-25.5")),
        ),
        ("SetLeverage", SetLeverage(account=ACCOUNT, market_id=1, leverage=Decimal(10))),
        (
            "SetMarginMode",
            SetMarginMode(account=ACCOUNT, market_id=1, margin_mode=MarginMode.CROSS),
        ),
        ("CreateSubaccount", CreateSubaccount(account=ACCOUNT)),
        (
            "Transfer",
            Transfer(
                from_=ACCOUNT, to=OTHER, amount=Decimal(25), signature_chain_id=SIGNATURE_CHAIN_ID
            ),
        ),
        (
            "RequestWithdrawal",
            RequestWithdrawal(amount=Decimal(25), signature_chain_id=SIGNATURE_CHAIN_ID),
        ),
        (
            "RegisterTradingKey",
            RegisterTradingKey(
                account=ACCOUNT,
                trading_key=TRADING_KEY,
                name="bot",
                signature_chain_id=SIGNATURE_CHAIN_ID,
            ),
        ),
        (
            "RevokeTradingKey",
            RevokeTradingKey(
                account=ACCOUNT, trading_key=TRADING_KEY, signature_chain_id=SIGNATURE_CHAIN_ID
            ),
        ),
        (
            "RenameTradingKey",
            RenameTradingKey(
                account=ACCOUNT,
                trading_key=TRADING_KEY,
                name="bot-2",
                signature_chain_id=SIGNATURE_CHAIN_ID,
            ),
        ),
    ]


def goldens() -> list[dict[str, Any]]:
    file = vectors("chain_goldens.json")
    envelope = file["envelope"]
    assert envelope == {
        "account": ACCOUNT,
        "nonce": NONCE,
        "expiresAt": EXPIRES_AT,
        "chainId": int(ChainId.MAINNET),
    }
    result: list[dict[str, Any]] = file["vectors"]
    return result


def envelope(payload: Payload) -> Transaction:
    return Transaction(
        account=ACCOUNT,
        nonce=NONCE,
        expires_at=EXPIRES_AT,
        chain_id=ChainId.MAINNET,
        payload=payload,
    )


def unhex(text: str) -> bytes:
    assert text.startswith("0x")
    return bytes.fromhex(text[2:])


@pytest.mark.parametrize(
    ("name", "payload", "golden"),
    [(name, payload, golden) for (name, payload), golden in zip(samples(), goldens(), strict=True)],
    ids=[name for name, _ in samples()],
)
def test_signed_bytes_and_digests_match_the_chain(
    name: str, payload: Payload, golden: dict[str, Any]
) -> None:
    assert golden["name"].lower() == name.lower()
    # The payload built here and the payload read from the golden's JSON must
    # both give the chain's bytes. `Decimal` equality ignores the scale, so
    # the JSON is compared too.
    assert payload == payload_from_json(golden["payload"])
    assert payload_to_json(payload) == golden["payload"]
    transaction = envelope(payload)
    assert transaction.signing_bytes() == unhex(golden["signingBytes"])
    assert transaction.signing_hash() == unhex(golden["signingHash"])
    assert Transaction.from_signing_bytes(unhex(golden["signingBytes"])) == transaction


def test_every_payload_has_a_golden() -> None:
    assert [type(payload) for _, payload in samples()] == list(PAYLOADS)


def test_malformed_bytes_are_refused() -> None:
    good = unhex(goldens()[0]["signingBytes"])

    with pytest.raises(BcsError):
        Transaction.from_signing_bytes(good[:36])
    with pytest.raises(ValueError, match="chain id"):
        Transaction.from_signing_bytes(good[:36] + b"\x02" + good[37:])
    with pytest.raises(ValueError, match="payload version"):
        Transaction.from_signing_bytes(good[:37] + b"\x01" + good[38:])
    with pytest.raises(BcsError):
        Transaction.from_signing_bytes(good + b"\x00")
    # 15 is the first index past the user payloads; 100 and up need a role.
    for index in (15, 100):
        with pytest.raises(BcsError, match="variant index"):
            Transaction.from_signing_bytes(good[:38] + bytes([index]) + good[39:])


def test_variant_index_is_the_declaration_order() -> None:
    for index, (name, payload) in enumerate(samples()):
        data = envelope(payload).signing_bytes()
        assert data[37] == 0, f"{name}: payload version"
        assert data[38] == index, f"{name}: variant index"
        assert index == payload.INDEX


def test_eip712_payloads_are_the_five_wallet_payloads() -> None:
    eip712 = [p.KIND for _, p in samples() if p.SCHEME is SigningScheme.EIP712]
    assert eip712 == [
        "transfer",
        "requestWithdrawal",
        "registerTradingKey",
        "revokeTradingKey",
        "renameTradingKey",
    ]
    for _, payload in samples():
        typed = envelope(payload).typed_data()
        assert (typed is not None) == (payload.SCHEME is SigningScheme.EIP712)


def test_a_signed_transaction_recovers_its_signer() -> None:
    key = Account.create()
    for name, payload in samples():
        signed = Transaction.new(key.address, payload, ChainId.TESTNET).sign(key)
        assert signed.signer() == key.address.lower(), name


def test_the_signature_covers_every_header_field() -> None:
    key = Account.create()
    transaction = envelope(SetLeverage(account=ACCOUNT, market_id=1, leverage=Decimal(10)))
    signed = transaction.sign(key)
    for other in (
        Transaction(
            account=OTHER,
            nonce=NONCE,
            expires_at=EXPIRES_AT,
            chain_id=ChainId.MAINNET,
            payload=transaction.payload,
        ),
        Transaction(
            account=ACCOUNT,
            nonce=NONCE + 1,
            expires_at=EXPIRES_AT,
            chain_id=ChainId.MAINNET,
            payload=transaction.payload,
        ),
        Transaction(
            account=ACCOUNT,
            nonce=NONCE,
            expires_at=EXPIRES_AT + 1,
            chain_id=ChainId.MAINNET,
            payload=transaction.payload,
        ),
        Transaction(
            account=ACCOUNT,
            nonce=NONCE,
            expires_at=EXPIRES_AT,
            chain_id=ChainId.TESTNET,
            payload=transaction.payload,
        ),
    ):
        assert other.with_signature(signed.signature).signer() != key.address.lower()


def test_decimals_are_canonicalized() -> None:
    def adjust(amount: str) -> Transaction:
        payload = AdjustIsolatedMargin(account=ACCOUNT, market_id=1, amount=Decimal(amount))
        return envelope(payload)

    half = adjust("0.5")
    half_padded = adjust("0.50")
    assert half.signing_bytes() == half_padded.signing_bytes()
    assert half.signing_hash() == half_padded.signing_hash()
    assert payload_to_json(half_padded.payload) == {
        "adjustIsolatedMargin": {"account": ACCOUNT, "marketId": 1, "amount": "0.5"}
    }
    assert half_padded.signing_bytes().hex().endswith("03302e35")

    hundred = adjust("100")
    hundred_padded = adjust("100.00")
    assert hundred.signing_bytes() == hundred_padded.signing_bytes()
    assert payload_to_json(hundred_padded.payload) == {
        "adjustIsolatedMargin": {"account": ACCOUNT, "marketId": 1, "amount": "100"}
    }

    zero = adjust("0")
    zero_padded = adjust("0.000")
    assert zero.signing_bytes() == zero_padded.signing_bytes()
    assert payload_to_json(zero_padded.payload) == {
        "adjustIsolatedMargin": {"account": ACCOUNT, "marketId": 1, "amount": "0"}
    }

    withdraw = envelope(
        RequestWithdrawal(amount=Decimal("2.5"), signature_chain_id=SIGNATURE_CHAIN_ID)
    )
    withdraw_padded = envelope(
        RequestWithdrawal(amount=Decimal("2.50"), signature_chain_id=SIGNATURE_CHAIN_ID)
    )
    assert withdraw.typed_data() == withdraw_padded.typed_data()
    assert withdraw.signing_hash() == withdraw_padded.signing_hash()
    assert payload_to_json(withdraw_padded.payload) == {
        "requestWithdrawal": {"assetId": 0, "amount": "2.5", "signatureChainId": SIGNATURE_CHAIN_ID}
    }

    transfer = envelope(
        Transfer(
            from_=ACCOUNT,
            to=OTHER,
            amount=Decimal("100"),
            signature_chain_id=SIGNATURE_CHAIN_ID,
        )
    )
    transfer_padded = envelope(
        Transfer(
            from_=ACCOUNT,
            to=OTHER,
            amount=Decimal("100.00"),
            signature_chain_id=SIGNATURE_CHAIN_ID,
        )
    )
    assert transfer.typed_data() == transfer_padded.typed_data()
    assert transfer.signing_hash() == transfer_padded.signing_hash()
    assert payload_to_json(transfer_padded.payload) == {
        "transfer": {
            "from": ACCOUNT,
            "to": OTHER,
            "assetId": 0,
            "amount": "100",
            "signatureChainId": SIGNATURE_CHAIN_ID,
        }
    }
