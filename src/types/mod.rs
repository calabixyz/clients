//! JSON types of the REST API. The WebSocket feed reuses them; its own
//! messages are in [`crate::ws`].
//!
//! Names follow the API documentation. Decimals are strings on the wire and
//! [`Decimal`](rust_decimal::Decimal) here. Times are unix milliseconds.

mod account;
mod common;
mod history;
mod leaderboard;
mod market;
mod outcome;
mod referral;
mod vault;

pub use account::*;
pub use common::*;
pub use history::*;
pub use leaderboard::*;
pub use market::*;
pub use outcome::*;
pub use referral::*;
pub use vault::*;
