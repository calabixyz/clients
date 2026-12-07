//! Signed requests about a wallet's invite codes.
//!
//! Invite codes live in the fullnode's database, not on chain. The wallet or
//! one of its trading keys signs a six-line text message (EIP-191), so a
//! trading key can manage codes without a wallet prompt.

use alloy_primitives::{Address, hex};
use alloy_signer::SignerSync;
use serde::{Deserialize, Serialize};

use crate::{ChainId, Error, SignedTransaction, tx::nonce::unix_ms};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum InviteCodeAction {
    List,
    Create,
    Cancel,
}

impl InviteCodeAction {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::List => "list",
            Self::Create => "create",
            Self::Cancel => "cancel",
        }
    }
}

/// The body of `POST /v1/invite-codes/{list,create,cancel}`.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct InviteCodesRequest {
    #[serde(skip)]
    action: InviteCodeAction,
    pub wallet: Address,
    /// The code to cancel. `None` for `list` and `create`.
    pub code: Option<String>,
    /// Unix milliseconds. The server accepts 5 minutes either way.
    pub issued_at: u64,
    pub signature: String,
}

impl InviteCodesRequest {
    pub fn list<S: SignerSync + ?Sized>(signer: &S, wallet: Address, chain_id: ChainId) -> Result<Self, Error> {
        Self::sign(signer, InviteCodeAction::List, wallet, None, chain_id, unix_ms())
    }

    pub fn create<S: SignerSync + ?Sized>(signer: &S, wallet: Address, chain_id: ChainId) -> Result<Self, Error> {
        Self::sign(signer, InviteCodeAction::Create, wallet, None, chain_id, unix_ms())
    }

    pub fn cancel<S: SignerSync + ?Sized>(
        signer: &S,
        wallet: Address,
        code: &str,
        chain_id: ChainId,
    ) -> Result<Self, Error> {
        Self::sign(
            signer,
            InviteCodeAction::Cancel,
            wallet,
            Some(code),
            chain_id,
            unix_ms(),
        )
    }

    pub fn sign<S: SignerSync + ?Sized>(
        signer: &S,
        action: InviteCodeAction,
        wallet: Address,
        code: Option<&str>,
        chain_id: ChainId,
        issued_at: u64,
    ) -> Result<Self, Error> {
        let message = request_message(action, wallet, code, chain_id, issued_at);
        let signature = signer.sign_message_sync(message.as_bytes())?;
        Ok(Self {
            action,
            wallet,
            code: code.map(str::to_owned),
            issued_at,
            signature: hex::encode_prefixed(signature.as_bytes()),
        })
    }

    pub fn action(&self) -> InviteCodeAction {
        self.action
    }
}

/// The text the wallet signs:
///
/// ```text
/// Calabi invite codes
/// Action: create
/// Wallet: 0x276c57e99bc2cc04ebb73d055a489cec1b5859e6
/// Code: -
/// Chain: 1
/// Issued: 1795858619000
/// ```
pub fn request_message(
    action: InviteCodeAction,
    wallet: Address,
    code: Option<&str>,
    chain_id: ChainId,
    issued_at: u64,
) -> String {
    format!(
        "Calabi invite codes\nAction: {}\nWallet: {wallet:#x}\nCode: {}\nChain: {}\nIssued: {issued_at}",
        action.as_str(),
        code.unwrap_or("-"),
        chain_id.id(),
    )
}

/// The body of `POST /v1/invite/redeem`: a new wallet joins with a referral
/// or invite code. `registration` is the wallet's own signed
/// `registerTradingKey`, valid for at most 5 minutes.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct InviteRedeemRequest {
    pub code: String,
    pub registration: SignedTransaction,
}
