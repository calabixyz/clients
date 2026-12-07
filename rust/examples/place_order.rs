//! Places a post-only bid 5% under the best bid of BTC/USDC, then cancels it.
//!
//! ```sh
//! CALABI_PRIVATE_KEY=0x… cargo run --example place_order
//! ```
//!
//! The key may be the account's own key or one of its trading keys. With a
//! trading key, set `CALABI_ACCOUNT` to the account it signs for.

use calabi_client::{
    Address, ChainId, PrivateKeySigner, RestClient, Transaction,
    tx::{CancelOrders, OrderRequest, PlaceOrder},
    types::{ExecutionResult, OrderSide},
};
use rust_decimal::{Decimal, RoundingStrategy, dec};

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let signer: PrivateKeySigner = std::env::var("CALABI_PRIVATE_KEY")?.parse()?;
    let account: Address = match std::env::var("CALABI_ACCOUNT") {
        Ok(account) => account.parse()?,
        Err(_) => signer.address(),
    };
    let client = RestClient::mainnet();

    let meta = client.meta().await?;
    let market = meta.market_by_symbol("BTC/USDC").ok_or("BTC/USDC is not listed")?;
    let book = client.l2_book(market.market_id, Some(1)).await?;
    let best_bid = book.bids.first().ok_or("the book has no bids")?.price;

    let price = round_to(best_bid * dec!(0.95), market.tick_size);
    let order = OrderRequest::limit(market.market_id, OrderSide::Buy, market.min_order_size, price).post_only();
    let placed = Transaction::new(account, PlaceOrder::single(order), ChainId::Mainnet)
        .sign(&signer)?
        .submit(&client)
        .await?;

    let Some(ExecutionResult::PlaceOrder(result)) = placed.result else {
        return Err("unexpected result".into());
    };
    let order = &result.orders[0];
    println!("order {} is {:?} at {price}", order.order_id, order.order_status);

    let cancelled = Transaction::new(account, CancelOrders::ids([order.order_id]), ChainId::Mainnet)
        .sign(&signer)?
        .submit(&client)
        .await?;
    println!("cancel: {:?}", cancelled.result);
    Ok(())
}

/// Rounds `price` down to a multiple of `tick`.
fn round_to(price: Decimal, tick: Decimal) -> Decimal {
    ((price / tick).round_dp_with_strategy(0, RoundingStrategy::ToZero) * tick).normalize()
}
