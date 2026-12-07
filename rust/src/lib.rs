//! Client for the Calabi exchange API.
//!
//! - [`tx`]: transaction payloads, the signed envelope and both signing
//!   schemes (BCS + EIP-191, EIP-712).
//! - [`types`]: the JSON types of the REST API.
//! - [`ws`]: the WebSocket protocol, and [`WsClient`] with the `ws` feature.
//! - [`RestClient`], with the `rest` feature.
//!
//! The protocol types do not depend on an async runtime. Disable the default
//! features to use them with your own HTTP or WebSocket stack.
//!
//! ```no_run
//! use calabi_client::{
//!     ChainId, PrivateKeySigner, RestClient, Transaction,
//!     tx::{OrderRequest, PlaceOrder},
//!     types::OrderSide,
//! };
//! use rust_decimal::dec;
//!
//! # async fn run() -> calabi_client::Result<()> {
//! let signer: PrivateKeySigner = std::env::var("CALABI_PRIVATE_KEY").unwrap().parse().unwrap();
//! let client = RestClient::mainnet();
//!
//! let order = OrderRequest::limit(0, OrderSide::Buy, dec!(0.01), dec!(40000)).post_only();
//! let committed = Transaction::new(signer.address(), PlaceOrder::single(order), ChainId::Mainnet)
//!     .sign(&signer)?
//!     .submit(&client)
//!     .await?;
//! println!("{:?}", committed.result);
//! # Ok(())
//! # }
//! ```

mod chain;
mod error;
pub mod invite;
mod serde_util;
pub mod tx;
pub mod types;
pub mod ws;

#[cfg(feature = "rest")]
mod rest;

pub use alloy_primitives::{Address, B256};
pub use alloy_signer::{Signature, Signer, SignerSync};
pub use alloy_signer_local::PrivateKeySigner;
pub use chain::{ChainId, MAINNET_REST_URL, MAINNET_WS_URL};
pub use error::{ApiError, Error, ErrorCode, ErrorDetails, ExchangeErrorView};
#[cfg(feature = "rest")]
pub use rest::{CandlesQuery, HistoryQuery, RestClient};
pub use rust_decimal::Decimal;
pub use tx::{Payload, SignedTransaction, Transaction};
#[cfg(feature = "ws")]
pub use ws::WsClient;

/// `Result` with this crate's [`Error`].
pub type Result<T, E = Error> = std::result::Result<T, E>;

/// The exchange API version (`GET /v1/version`) this crate implements.
pub const API_VERSION: u32 = 20;
