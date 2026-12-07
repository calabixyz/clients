"""The envelope around a payload, its signed bytes and its signature."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from calabi_bcs import Deserializer, Serializer
from eth_account import Account
from eth_account.datastructures import SignedMessage
from eth_account.messages import SignableMessage, encode_defunct, encode_typed_data
from eth_utils.crypto import keccak

from calabi_client.chain import ChainId
from calabi_client.tx.nonce import next_nonce, unix_ms
from calabi_client.tx.payload import (
    PAYLOADS,
    BindReferrer,
    ClaimReferralRewards,
    Payload,
    RegisterTradingKey,
    RenameTradingKey,
    RequestWithdrawal,
    RevokeTradingKey,
    Transfer,
    _u64,
    payload_from_json,
    payload_to_json,
    read_payload,
    write_payload,
)
from calabi_client.values import address, address_bytes, decimal_text

#: Default lifetime of a transaction. Keep it short: it bounds how long an
#: unanswered transaction can still execute.
DEFAULT_EXPIRY_MS = 30_000

#: Prefix of the EIP-191 message, before its keccak256: the hash domain of the
#: chain's `SigningTransaction` type.
SIGNING_DOMAIN = b"Calabi::SigningTransaction"

#: The payload version the chain reads a JSON payload as.
PAYLOAD_V0 = 0

_ZERO_ADDRESS = "0x" + "00" * 20

_DOMAIN_TYPE = [
    {"name": "name", "type": "string"},
    {"name": "version", "type": "string"},
    {"name": "chainId", "type": "uint256"},
    {"name": "verifyingContract", "type": "address"},
]


class MessageSigner(Protocol):
    """Anything that signs an `eth_account` message, such as a `LocalAccount`."""

    def sign_message(self, signable_message: SignableMessage) -> SignedMessage: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Transaction:
    """A transaction before it is signed."""

    account: str
    """The account the transaction acts for: a master or a subaccount address.
    The signer must be its owner or one of the owner's trading keys."""
    nonce: int
    """Unique per signer, within a day of the block time. Unix ms by convention."""
    expires_at: int
    """Unix ms. The transaction cannot execute in a block at or after this time."""
    chain_id: ChainId
    payload: Payload

    def __post_init__(self) -> None:
        object.__setattr__(self, "account", address(self.account))
        _u64(self.nonce, "nonce")
        _u64(self.expires_at, "expires_at")
        object.__setattr__(self, "chain_id", ChainId(self.chain_id))
        if not isinstance(self.payload, PAYLOADS):
            raise TypeError(f"not a payload: {type(self.payload).__name__}")

    @classmethod
    def new(
        cls,
        account: str,
        payload: Payload,
        chain_id: ChainId,
        *,
        nonce: int | None = None,
        expiry_ms: int = DEFAULT_EXPIRY_MS,
    ) -> Transaction:
        """A transaction with the next nonce of this process, expiring
        `expiry_ms` from now."""
        return cls(
            account=account,
            nonce=next_nonce() if nonce is None else nonce,
            expires_at=unix_ms() + expiry_ms,
            chain_id=chain_id,
            payload=payload,
        )

    def signing_bytes(self) -> bytes:
        """The BCS bytes of the envelope: a 37-byte header (account, nonce,
        expiry, chain id), then the payload version and the payload."""
        serializer = Serializer()
        serializer.fixed_bytes(address_bytes(self.account), 20)
        serializer.u64(self.nonce)
        serializer.u64(self.expires_at)
        serializer.u8(int(self.chain_id))
        serializer.u8(PAYLOAD_V0)
        write_payload(serializer, self.payload)
        return serializer.output()

    @classmethod
    def from_signing_bytes(cls, data: bytes) -> Transaction:
        """Reads back the bytes of `signing_bytes()`."""
        deserializer = Deserializer(data)
        account = "0x" + deserializer.fixed_bytes(20).hex()
        nonce = deserializer.u64()
        expires_at = deserializer.u64()
        chain_id = deserializer.u8()
        if chain_id not in (ChainId.TESTNET, ChainId.MAINNET):
            raise ValueError(f"unknown chain id {chain_id}")
        version = deserializer.u8()
        if version != PAYLOAD_V0:
            raise ValueError(f"unknown payload version {version}")
        payload = read_payload(deserializer)
        deserializer.finish()
        return cls(
            account=account,
            nonce=nonce,
            expires_at=expires_at,
            chain_id=ChainId(chain_id),
            payload=payload,
        )

    def signing_message(self) -> bytes:
        """The EIP-191 message of a BCS-signed payload:
        `keccak256("Calabi::SigningTransaction") ‖ BCS`. A wallet signs it with
        `personal_sign`. EIP-712 payloads do not use it."""
        return keccak(SIGNING_DOMAIN) + self.signing_bytes()

    def typed_data(self) -> dict[str, Any] | None:
        """The EIP-712 typed data (`eth_signTypedData_v4`) of an EIP-712
        payload, for a wallet to display and sign. `None` for the others."""
        payload = self.payload
        members: list[tuple[str, str, str | int]]
        if isinstance(payload, RegisterTradingKey):
            members = [
                ("account", "address", payload.account),
                ("tradingKey", "address", payload.trading_key),
                ("name", "string", payload.name),
            ]
        elif isinstance(payload, RevokeTradingKey):
            members = [
                ("account", "address", payload.account),
                ("tradingKey", "address", payload.trading_key),
            ]
        elif isinstance(payload, RenameTradingKey):
            members = [
                ("account", "address", payload.account),
                ("tradingKey", "address", payload.trading_key),
                ("name", "string", payload.name),
            ]
        elif isinstance(payload, RequestWithdrawal):
            members = [
                ("account", "address", self.account),
                ("assetId", "uint64", payload.asset_id),
                ("amount", "string", decimal_text(payload.amount)),
            ]
        elif isinstance(payload, Transfer):
            members = [
                ("from", "address", payload.from_),
                ("to", "address", payload.to),
                ("assetId", "uint64", payload.asset_id),
                ("amount", "string", decimal_text(payload.amount)),
            ]
        elif isinstance(payload, BindReferrer):
            members = [
                ("account", "address", self.account),
                ("referrer", "address", payload.referrer),
            ]
        elif isinstance(payload, ClaimReferralRewards):
            members = [("account", "address", self.account)]
        else:
            return None

        # Every type ends with the envelope, so a signature authorizes one
        # transaction until it expires.
        members += [
            ("signatureChainId", "uint64", payload.signature_chain_id),
            ("calabiChainId", "uint64", int(self.chain_id)),
            ("nonce", "uint64", self.nonce),
            ("expiresAt", "uint64", self.expires_at),
        ]
        primary_type = type(payload).__name__
        return {
            "types": {
                "EIP712Domain": _DOMAIN_TYPE,
                primary_type: [{"name": name, "type": kind} for name, kind, _ in members],
            },
            "primaryType": primary_type,
            "domain": {
                "name": "Calabi::SigningTransaction",
                "version": "2",
                # The wallet's chain, not the Calabi chain id.
                "chainId": payload.signature_chain_id,
                "verifyingContract": _ZERO_ADDRESS,
            },
            "message": {name: value for name, _, value in members},
        }

    def signable_message(self) -> SignableMessage:
        """The message the key signs, in the payload's scheme."""
        typed = self.typed_data()
        if typed is not None:
            return encode_typed_data(full_message=typed)
        return encode_defunct(primitive=self.signing_message())

    def signing_hash(self) -> bytes:
        """The 32-byte digest the key signs."""
        message = self.signable_message()
        return keccak(b"\x19" + message.version + message.header + message.body)

    def sign(self, signer: MessageSigner) -> SignedTransaction:
        signed = signer.sign_message(self.signable_message())
        return self.with_signature(bytes(signed.signature))

    def with_signature(self, signature: bytes) -> SignedTransaction:
        """Attaches a signature made elsewhere, for example by a wallet."""
        return SignedTransaction(transaction=self, signature=signature)


@dataclass(frozen=True, slots=True, kw_only=True)
class SignedTransaction:
    """A signed transaction: the body of `POST /v1/exchange`.

    Submitting the same signed transaction again is safe. It answers with the
    outcome of the first submission, so resend it after a timeout instead of
    signing a new one.
    """

    transaction: Transaction
    signature: bytes
    """65 bytes: `r ‖ s ‖ v`."""

    def __post_init__(self) -> None:
        if not isinstance(self.transaction, Transaction):
            raise TypeError("transaction must be a Transaction")
        if not isinstance(self.signature, bytes | bytearray) or len(self.signature) != 65:
            raise ValueError("a signature is 65 bytes")
        object.__setattr__(self, "signature", bytes(self.signature))

    def signer(self) -> str:
        """The address that signed, recovered from the signature."""
        recovered = Account.recover_message(
            self.transaction.signable_message(), signature=self.signature
        )
        return str(recovered).lower()

    def to_json(self) -> dict[str, Any]:
        transaction = self.transaction
        return {
            "account": transaction.account,
            "nonce": transaction.nonce,
            "expiresAt": transaction.expires_at,
            "chainId": int(transaction.chain_id),
            "payload": payload_to_json(transaction.payload),
            "signature": "0x" + self.signature.hex(),
        }

    @classmethod
    def from_json(cls, data: object) -> SignedTransaction:
        if not isinstance(data, dict):
            raise TypeError("expected a JSON object")
        keys = {"account", "nonce", "expiresAt", "chainId", "payload", "signature"}
        if set(data) != keys:
            raise ValueError(f"JSON keys must be {sorted(keys)}, got {sorted(data)}")
        signature = data["signature"]
        if not isinstance(signature, str) or not signature.startswith("0x"):
            raise ValueError("signature must be 0x-prefixed hex")
        return cls(
            transaction=Transaction(
                account=data["account"],
                nonce=data["nonce"],
                expires_at=data["expiresAt"],
                chain_id=ChainId(data["chainId"]),
                payload=payload_from_json(data["payload"]),
            ),
            signature=bytes.fromhex(signature[2:]),
        )
