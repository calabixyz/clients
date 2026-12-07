//! The WebSocket feed (`/ws`).
//!
//! A client subscribes to topics. The server acknowledges, sends each topic's
//! snapshot, then live frames in ledger order. To keep a topic's state:
//!
//! - replace it with every snapshot (after a subscribe, a `resync` or a
//!   reconnect);
//! - apply live frames in arrival order;
//! - after a reconnect, subscribe again: subscriptions do not survive the
//!   connection.

#[cfg(feature = "ws")]
mod client;
mod protocol;

#[cfg(feature = "ws")]
pub use client::WsClient;
pub use protocol::*;
