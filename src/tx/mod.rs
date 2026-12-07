//! Transactions: the payloads, the envelope around them and its signature.
//!
//! Build a [`Transaction`] from an account and a payload, sign it into a
//! [`SignedTransaction`], then submit that. The signer is the account's owner
//! or one of the owner's trading keys. Payloads that manage trading keys or
//! referrals must be signed by the owner itself.

pub mod nonce;
mod payload;
mod signing;

pub use payload::*;
pub use signing::{DEFAULT_EXPIRY, SignedTransaction, Transaction};
