"""Signed requests about a wallet's invite codes, and joining with a code.

Invite codes live in the server's database, not on chain. The wallet or one of
its trading keys signs a six-line text message (EIP-191), so a trading key can
manage codes without a wallet prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from eth_account import Account
from eth_account.messages import encode_defunct

from calabi_client.chain import ChainId
from calabi_client.tx.nonce import unix_ms
from calabi_client.tx.signing import MessageSigner, SignedTransaction
from calabi_client.values import address

__all__ = ["InviteCodeAction", "InviteCodesRequest", "InviteRedeemRequest", "request_message"]


class InviteCodeAction(StrEnum):
    LIST = "list"
    CREATE = "create"
    CANCEL = "cancel"


def request_message(
    action: InviteCodeAction,
    wallet: str,
    code: str | None,
    chain_id: ChainId,
    issued_at: int,
) -> str:
    """The text the wallet signs::

    Calabi invite codes
    Action: create
    Wallet: 0x276c57e99bc2cc04ebb73d055a489cec1b5859e6
    Code: -
    Chain: 1
    Issued: 1795858619000
    """
    return (
        "Calabi invite codes\n"
        f"Action: {InviteCodeAction(action).value}\n"
        f"Wallet: {address(wallet)}\n"
        f"Code: {'-' if code is None else code}\n"
        f"Chain: {int(chain_id)}\n"
        f"Issued: {issued_at}"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class InviteCodesRequest:
    """The body of `POST /v1/invite-codes/{list,create,cancel}`."""

    action: InviteCodeAction
    wallet: str
    code: str | None
    """The code to cancel. `None` for `list` and `create`."""
    issued_at: int
    """Unix ms. The server accepts 5 minutes either way."""
    signature: bytes

    @classmethod
    def sign(
        cls,
        signer: MessageSigner,
        action: InviteCodeAction,
        wallet: str,
        chain_id: ChainId,
        *,
        code: str | None = None,
        issued_at: int | None = None,
    ) -> InviteCodesRequest:
        action = InviteCodeAction(action)
        if (action is InviteCodeAction.CANCEL) != (code is not None):
            raise ValueError("a cancel names its code; list and create name none")
        issued_at = unix_ms() if issued_at is None else issued_at
        message = request_message(action, wallet, code, chain_id, issued_at)
        signed = signer.sign_message(encode_defunct(text=message))
        return cls(
            action=action,
            wallet=address(wallet),
            code=code,
            issued_at=issued_at,
            signature=bytes(signed.signature),
        )

    def signer(self, chain_id: ChainId) -> str:
        """The address that signed, recovered from the signature."""
        message = request_message(self.action, self.wallet, self.code, chain_id, self.issued_at)
        signable = encode_defunct(text=message)
        return str(Account.recover_message(signable, signature=self.signature)).lower()

    def to_json(self) -> dict[str, Any]:
        return {
            "wallet": self.wallet,
            "code": self.code,
            "issuedAt": self.issued_at,
            "signature": "0x" + self.signature.hex(),
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class InviteRedeemRequest:
    """The body of `POST /v1/invite/redeem`: a new wallet joins with a referral
    or invite code. `registration` is the wallet's own signed
    `RegisterTradingKey`, valid for at most 5 minutes."""

    code: str
    registration: SignedTransaction

    def to_json(self) -> dict[str, Any]:
        return {"code": self.code, "registration": self.registration.to_json()}

    @classmethod
    def from_json(cls, data: Any) -> InviteRedeemRequest:
        if not isinstance(data, dict) or set(data) != {"code", "registration"}:
            raise ValueError("an invite redeem request has exactly `code` and `registration`")
        return cls(
            code=data["code"], registration=SignedTransaction.from_json(data["registration"])
        )
