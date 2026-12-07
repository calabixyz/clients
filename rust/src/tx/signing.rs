use std::time::Duration;

use alloy_primitives::{Address, B256, Signature, eip191_hash_message, keccak256};
use alloy_signer::{Signer, SignerSync};
use serde::{Deserialize, Serialize};

use super::{
    Payload,
    nonce::{self, unix_ms},
};
use crate::{ChainId, Error, serde_util};

/// Default lifetime of a transaction. Keep it short: it bounds how long an
/// unanswered transaction can still execute.
pub const DEFAULT_EXPIRY: Duration = Duration::from_secs(30);

/// Prefix of the EIP-191 message, before its keccak256: the hash domain of the
/// chain's `SigningTransaction` type.
const SIGNING_DOMAIN: &[u8] = b"Calabi::SigningTransaction";

/// The payload version the chain reads the JSON payload as.
const PAYLOAD_V0: u8 = 0;

/// A transaction before it is signed.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Transaction {
    /// The account the transaction acts for: a master or a subaccount
    /// address. The signer must be its owner or one of the owner's trading
    /// keys.
    pub account: Address,
    /// Unique per signer, within a day of the block time. Unix milliseconds by
    /// convention.
    pub nonce: u64,
    /// Unix milliseconds. The transaction cannot execute in a block at or
    /// after this time.
    pub expires_at: u64,
    pub chain_id: ChainId,
    pub payload: Payload,
}

impl Transaction {
    /// A transaction with the next nonce of this process and an expiry of
    /// [`DEFAULT_EXPIRY`].
    pub fn new(account: Address, payload: impl Into<Payload>, chain_id: ChainId) -> Self {
        Self {
            account,
            nonce: nonce::next(),
            expires_at: unix_ms() + DEFAULT_EXPIRY.as_millis() as u64,
            chain_id,
            payload: payload.into(),
        }
    }

    pub fn with_nonce(mut self, nonce: u64) -> Self {
        self.nonce = nonce;
        self
    }

    pub fn with_expires_at(mut self, expires_at: u64) -> Self {
        self.expires_at = expires_at;
        self
    }

    /// Expires `lifetime` from now.
    pub fn with_expiry(self, lifetime: Duration) -> Self {
        self.with_expires_at(unix_ms() + lifetime.as_millis() as u64)
    }

    /// The BCS bytes of the envelope: a 37-byte header (account, nonce,
    /// expiry, chain id), then the payload version and the payload.
    pub fn signing_bytes(&self) -> Result<Vec<u8>, Error> {
        let mut bytes = Vec::with_capacity(64);
        bytes.extend_from_slice(self.account.as_slice());
        bytes.extend_from_slice(&self.nonce.to_le_bytes());
        bytes.extend_from_slice(&self.expires_at.to_le_bytes());
        bytes.push(self.chain_id.id());
        bytes.push(PAYLOAD_V0);
        calabi_bcs::serialize_into(&mut bytes, &self.payload)?;
        Ok(bytes)
    }

    /// Reads back the bytes of [`signing_bytes`](Self::signing_bytes).
    pub fn from_signing_bytes(bytes: &[u8]) -> Result<Self, Error> {
        let mut rest = bytes;
        let account = Address::from(take::<20>(&mut rest)?);
        let nonce = u64::from_le_bytes(take(&mut rest)?);
        let expires_at = u64::from_le_bytes(take(&mut rest)?);
        let [chain_id] = take(&mut rest)?;
        let chain_id = ChainId::try_from(chain_id).map_err(|_| Error::MalformedBytes("unknown chain id"))?;
        let [version] = take(&mut rest)?;
        if version != PAYLOAD_V0 {
            return Err(Error::MalformedBytes("unknown payload version"));
        }
        Ok(Self {
            account,
            nonce,
            expires_at,
            chain_id,
            payload: calabi_bcs::from_bytes(rest)?,
        })
    }

    /// The EIP-191 message of a BCS-signed payload:
    /// `keccak256("Calabi::SigningTransaction") ‖ BCS`. A wallet signs it with
    /// `personal_sign`. EIP-712 payloads do not use it.
    pub fn signing_message(&self) -> Result<Vec<u8>, Error> {
        let mut message = keccak256(SIGNING_DOMAIN).to_vec();
        message.extend_from_slice(&self.signing_bytes()?);
        Ok(message)
    }

    /// The digest the key signs, in the payload's [scheme](Payload::signing_scheme).
    pub fn signing_hash(&self) -> Result<B256, Error> {
        match eip712::signing_hash(self) {
            Some(hash) => Ok(hash),
            None => Ok(eip191_hash_message(self.signing_message()?)),
        }
    }

    pub fn sign<S: SignerSync + ?Sized>(self, signer: &S) -> Result<SignedTransaction, Error> {
        let signature = signer.sign_hash_sync(&self.signing_hash()?)?;
        Ok(self.into_signed(signature))
    }

    pub async fn sign_async<S: Signer + ?Sized>(self, signer: &S) -> Result<SignedTransaction, Error> {
        let signature = signer.sign_hash(&self.signing_hash()?).await?;
        Ok(self.into_signed(signature))
    }

    /// Attaches a signature made elsewhere, for example by a wallet.
    pub fn into_signed(self, signature: Signature) -> SignedTransaction {
        SignedTransaction {
            account: self.account,
            nonce: self.nonce,
            expires_at: self.expires_at,
            chain_id: self.chain_id,
            payload: self.payload,
            signature,
        }
    }
}

/// A signed transaction: the body of `POST /v1/exchange`.
///
/// Submitting the same signed transaction again is safe. It answers with the
/// outcome of the first submission, so resend it after a timeout instead of
/// signing a new one.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct SignedTransaction {
    pub account: Address,
    pub nonce: u64,
    pub expires_at: u64,
    pub chain_id: ChainId,
    pub payload: Payload,
    #[serde(with = "serde_util::signature")]
    pub signature: Signature,
}

impl SignedTransaction {
    pub fn unsigned(&self) -> Transaction {
        Transaction {
            account: self.account,
            nonce: self.nonce,
            expires_at: self.expires_at,
            chain_id: self.chain_id,
            payload: self.payload.clone(),
        }
    }

    /// The address that signed, recovered from the signature.
    pub fn signer(&self) -> Result<Address, Error> {
        let hash = self.unsigned().signing_hash()?;
        self.signature
            .recover_address_from_prehash(&hash)
            .map_err(|error| Error::Signer(error.into()))
    }

    #[cfg(feature = "rest")]
    pub async fn submit(&self, client: &crate::RestClient) -> Result<crate::types::CommittedTransaction, Error> {
        client.submit(self).await
    }
}

fn take<const N: usize>(bytes: &mut &[u8]) -> Result<[u8; N], Error> {
    let (head, rest) = bytes
        .split_first_chunk::<N>()
        .ok_or(Error::MalformedBytes("truncated envelope"))?;
    *bytes = rest;
    Ok(*head)
}

/// Typed data of the EIP-712 payloads. Each struct ends with the envelope's
/// nonce and expiry, so one signature authorizes one transaction.
mod eip712 {
    use alloy_primitives::{Address, B256};
    use alloy_sol_types::{Eip712Domain, SolStruct, eip712_domain, sol};

    use super::Transaction;
    use crate::tx::Payload;

    sol! {
        struct RegisterTradingKey {
            address account;
            address tradingKey;
            string name;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }

        struct RevokeTradingKey {
            address account;
            address tradingKey;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }

        struct RenameTradingKey {
            address account;
            address tradingKey;
            string name;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }

        struct RequestWithdrawal {
            address account;
            uint64 assetId;
            string amount;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }

        struct Transfer {
            address from;
            address to;
            uint64 assetId;
            string amount;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }

        struct BindReferrer {
            address account;
            address referrer;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }

        struct ClaimReferralRewards {
            address account;
            uint64 signatureChainId;
            uint64 calabiChainId;
            uint64 nonce;
            uint64 expiresAt;
        }
    }

    /// The domain's chain id is the wallet's (`signatureChainId`), not the
    /// Calabi chain id.
    fn domain(signature_chain_id: u64) -> Eip712Domain {
        eip712_domain! {
            name: "Calabi::SigningTransaction",
            version: "2",
            chain_id: signature_chain_id,
            verifying_contract: Address::ZERO,
        }
    }

    /// The EIP-712 digest, or `None` for a payload signed with BCS + EIP-191.
    pub(super) fn signing_hash(tx: &Transaction) -> Option<B256> {
        let calabi_chain_id = u64::from(tx.chain_id.id());
        let (nonce, expires_at) = (tx.nonce, tx.expires_at);

        let hash = match &tx.payload {
            Payload::RegisterTradingKey(p) => RegisterTradingKey {
                account: p.account,
                tradingKey: p.trading_key,
                name: p.name.clone(),
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            Payload::RevokeTradingKey(p) => RevokeTradingKey {
                account: p.account,
                tradingKey: p.trading_key,
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            Payload::RenameTradingKey(p) => RenameTradingKey {
                account: p.account,
                tradingKey: p.trading_key,
                name: p.name.clone(),
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            Payload::RequestWithdrawal(p) => RequestWithdrawal {
                account: tx.account,
                assetId: p.asset_id,
                amount: p.amount.to_string(),
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            Payload::Transfer(p) => Transfer {
                from: p.from,
                to: p.to,
                assetId: p.asset_id,
                amount: p.amount.to_string(),
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            Payload::BindReferrer(p) => BindReferrer {
                account: tx.account,
                referrer: p.referrer,
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            Payload::ClaimReferralRewards(p) => ClaimReferralRewards {
                account: tx.account,
                signatureChainId: p.signature_chain_id,
                calabiChainId: calabi_chain_id,
                nonce,
                expiresAt: expires_at,
            }
            .eip712_signing_hash(&domain(p.signature_chain_id)),
            _ => return None,
        };
        Some(hash)
    }
}
