"""Test vectors in `testdata/vectors/`, shared by every client:

- `transactions.json`: complete signed requests by a public test key (account
  0 of Anvil and Hardhat; never fund it), with the signed bytes, the digest
  and, for EIP-712 payloads, the typed data a wallet signs.
- `encoding.json`: the BCS bytes of single fields and structs.
"""

from collections.abc import Callable
from typing import Any

import pytest
from calabi_bcs import Deserializer, Serializer, decode, encode
from eth_account import Account
from eth_account.messages import encode_typed_data
from eth_utils.crypto import keccak
from helpers import vectors

from calabi_client import SignedTransaction, Transaction
from calabi_client.tx import (
    DEFAULT_SIGNATURE_CHAIN_ID,
    AdjustIsolatedMargin,
    CancelOrders,
    OrderRequest,
    PlaceOrder,
    RegisterTradingKey,
    SetPositionTpSl,
    SetReferralCode,
    SigningScheme,
    Transfer,
    Trigger,
    VaultDeposit,
    VaultRequestWithdraw,
    payload_from_json,
    payload_to_json,
    read_payload,
    write_payload,
)
from calabi_client.tx.payload import (
    _MARGIN_MODES,
    _SIDES,
    _TIMES_IN_FORCE,
    order_type_from_json,
    read_order_type,
    read_trigger_execution,
    trigger_execution_from_json,
)
from calabi_client.types import MarginMode, OrderSide, TimeInForce

TRANSACTIONS = vectors("transactions.json")


def unhex(text: str) -> bytes:
    assert text.startswith("0x")
    return bytes.fromhex(text[2:])


def by_name(vector: dict[str, Any]) -> str:
    name: str = vector["name"]
    return name


transaction_vectors = pytest.mark.parametrize("vector", TRANSACTIONS["vectors"], ids=by_name)


def signed(vector: dict[str, Any]) -> SignedTransaction:
    return SignedTransaction.from_json(vector["request"])


def test_eip191_prefix() -> None:
    assert keccak(b"Calabi::SigningTransaction") == unhex(TRANSACTIONS["eip191Prefix"])


@transaction_vectors
def test_requests_encode_as_sent(vector: dict[str, Any]) -> None:
    assert signed(vector).to_json() == vector["request"]


@transaction_vectors
def test_signing_bytes_and_hash(vector: dict[str, Any]) -> None:
    transaction = signed(vector).transaction
    assert SigningScheme(vector["scheme"]) == transaction.payload.SCHEME
    assert transaction.signing_bytes() == unhex(vector["signingBytes"])
    assert transaction.signing_hash() == unhex(vector["signingHash"])


@transaction_vectors
def test_signing_bytes_decode_to_the_transaction(vector: dict[str, Any]) -> None:
    """The signed bytes alone rebuild the whole transaction."""
    decoded = Transaction.from_signing_bytes(unhex(vector["signingBytes"]))
    assert decoded == signed(vector).transaction
    assert payload_to_json(decoded.payload) == vector["request"]["payload"]


@transaction_vectors
def test_signatures_are_reproducible(vector: dict[str, Any]) -> None:
    """ECDSA signatures are deterministic (RFC 6979): signing again gives the
    same request, byte for byte."""
    key = Account.from_key(TRANSACTIONS["privateKey"])
    assert key.address.lower() == TRANSACTIONS["signer"]
    again = signed(vector).transaction.sign(key)
    assert again.to_json() == vector["request"]
    assert again.signer() == TRANSACTIONS["signer"]


def test_default_signature_chain_id_is_accepted() -> None:
    """The constructors' default `signatureChainId` is one the chain accepts."""
    vector = next(
        v for v in TRANSACTIONS["vectors"] if v["name"] == "transfer, signed without a wallet"
    )
    transfer = signed(vector).transaction.payload
    assert isinstance(transfer, Transfer)
    assert transfer.signature_chain_id == DEFAULT_SIGNATURE_CHAIN_ID
    assert transfer == Transfer(from_=transfer.from_, to=transfer.to, amount=transfer.amount)


def encode_type(typed: dict[str, Any]) -> str:
    """EIP-712 `encodeType` of a primary type without nested struct types."""
    primary = typed["primaryType"]
    members = ",".join(f"{m['type']} {m['name']}" for m in typed["types"][primary])
    return f"{primary}({members})"


@transaction_vectors
def test_typed_data(vector: dict[str, Any]) -> None:
    """The typed data is the wallet request exactly, and hashes to the digest
    the key signs through a generic EIP-712 implementation, as a wallet would
    hash it."""
    typed = signed(vector).transaction.typed_data()
    assert typed == vector.get("typedData")
    if typed is None:
        assert vector["scheme"] == "eip191"
        assert vector.get("eip712") is None
        return
    parts = vector["eip712"]
    assert encode_type(typed) == parts["encodeType"]
    assert keccak(text=parts["encodeType"]) == unhex(parts["typeHash"])
    message = encode_typed_data(full_message=vector["typedData"])
    assert message.header == unhex(parts["domainSeparator"])
    assert message.body == unhex(parts["structHash"])
    preimage = b"\x19\x01" + message.header + message.body
    assert keccak(preimage) == unhex(vector["signingHash"])


# ─── Field encodings ─────────────────────────────────────────────────────────


def check(
    vector: dict[str, Any],
    from_json: Callable[[Any], Any],
    write: Callable[[Serializer, Any], None],
    read: Callable[[Deserializer], Any],
    to_json: Callable[[Any], Any],
) -> None:
    value = from_json(vector["json"])
    serializer = Serializer()
    write(serializer, value)
    assert serializer.output() == unhex(vector["bcs"]), "encode"
    deserializer = Deserializer(unhex(vector["bcs"]))
    decoded = read(deserializer)
    deserializer.finish()
    assert decoded == value, "decode"
    assert to_json(decoded) == vector["json"], "json"


def enum_codec(members: tuple[Any, ...], cls: type[Any]) -> tuple[Callable[..., Any], ...]:
    def write(serializer: Serializer, value: Any) -> None:
        serializer.variant_index(members.index(value))

    def read(deserializer: Deserializer) -> Any:
        return members[deserializer.variant_index()]

    return cls, write, read, lambda value: value.value


def struct_codec(cls: Any) -> tuple[Callable[..., Any], ...]:
    return (
        cls.from_json,
        lambda serializer, value: serializer.struct(value),
        lambda deserializer: deserializer.struct(cls),
        lambda value: value.to_json(),
    )


def enum_value_codec(
    from_json: Callable[[Any], Any], read: Callable[[Deserializer], Any]
) -> tuple[Callable[..., Any], ...]:
    return (
        from_json,
        lambda serializer, value: serializer.struct(value),
        read,
        lambda value: value.to_json(),
    )


CODECS: dict[str, tuple[Callable[..., Any], ...]] = {
    "OrderSide": enum_codec(_SIDES, OrderSide),
    "TimeInForce": enum_codec(_TIMES_IN_FORCE, TimeInForce),
    "MarginMode": enum_codec(_MARGIN_MODES, MarginMode),
    "TriggerExecution": enum_value_codec(trigger_execution_from_json, read_trigger_execution),
    "OrderType": enum_value_codec(order_type_from_json, read_order_type),
    "Trigger": struct_codec(Trigger),
    "OrderRequest": struct_codec(OrderRequest),
    "PlaceOrder": struct_codec(PlaceOrder),
    "CancelOrders": struct_codec(CancelOrders),
    "SetPositionTpSl": struct_codec(SetPositionTpSl),
    "VaultDeposit": struct_codec(VaultDeposit),
    "AdjustIsolatedMargin": struct_codec(AdjustIsolatedMargin),
    "VaultRequestWithdraw": struct_codec(VaultRequestWithdraw),
    "RegisterTradingKey": struct_codec(RegisterTradingKey),
    "SetReferralCode": struct_codec(SetReferralCode),
    "Payload": (payload_from_json, write_payload, read_payload, payload_to_json),
}

ENCODINGS = vectors("encoding.json")["vectors"]


@pytest.mark.parametrize(
    "vector", ENCODINGS, ids=[f"{v['type']}-{i}" for i, v in enumerate(ENCODINGS)]
)
def test_field_encodings(vector: dict[str, Any]) -> None:
    check(vector, *CODECS[vector["type"]])


def test_every_encoding_type_has_a_codec() -> None:
    assert {v["type"] for v in ENCODINGS} == set(CODECS)


def test_struct_helpers_match_the_serializer() -> None:
    """`encode` and `decode` give the same bytes as the codecs above."""
    structs: dict[str, Any] = {
        "Trigger": Trigger,
        "OrderRequest": OrderRequest,
        "PlaceOrder": PlaceOrder,
        "VaultDeposit": VaultDeposit,
    }
    for vector in ENCODINGS:
        cls = structs.get(vector["type"])
        if cls is not None:
            value = cls.from_json(vector["json"])
            assert encode(value) == unhex(vector["bcs"])
            assert decode(cls, unhex(vector["bcs"])) == value
