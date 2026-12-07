//! Streams the BTC/USDC book and, with `CALABI_ACCOUNT` set, an account.
//!
//! ```sh
//! cargo run --example stream
//! ```

use calabi_client::{
    WsClient,
    ws::{AccountFrame, ServerMessage, StreamData, Subscription},
};

const BTC_USDC: u64 = 0;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut ws = WsClient::connect_mainnet().await?;

    let mut subscriptions = vec![Subscription::L2Book {
        market_id: BTC_USDC,
        nlevels: Some(5),
    }];
    if let Ok(account) = std::env::var("CALABI_ACCOUNT") {
        subscriptions.push(Subscription::Account {
            address: account.parse()?,
        });
    }
    ws.subscribe(subscriptions).await?;

    while let Some(message) = ws.next_message().await {
        match message? {
            ServerMessage::Stream { data, .. } => match data {
                StreamData::L2Book(book) => {
                    let best = |levels: &[calabi_client::types::L2Level]| levels.first().map(|level| level.price);
                    println!("book: {:?} / {:?}", best(&book.bids), best(&book.asks));
                }
                StreamData::Account(frame) => match *frame {
                    AccountFrame::AccountState(state) => println!("account: equity {}", state.summary.account_equity),
                    AccountFrame::Fill(fill) => println!("fill: {} @ {}", fill.fill.size, fill.fill.price),
                    other => println!("account: {other:?}"),
                },
                _ => {}
            },
            ServerMessage::SubscriptionError { error, topic } => eprintln!("{topic:?}: {error}"),
            ServerMessage::Resync { topic } => eprintln!("{topic}: resync, a snapshot follows"),
            _ => {}
        }
    }
    Ok(())
}
