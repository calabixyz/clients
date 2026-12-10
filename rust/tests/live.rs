//! Read-only checks against mainnet. They send no transaction.
//!
//! ```sh
//! cargo test --test live -- --ignored
//! ```
//!
//! Set `CALABI_REST_URL` and `CALABI_WS_URL` to check another fullnode, and
//! `CALABI_ACCOUNT` to read another account.

use std::time::Duration;

use calabi_client::{
    Address, Error, ErrorCode, HistoryQuery, MAINNET_REST_URL, MAINNET_WS_URL, RestClient, WsClient,
    types::{CandleResolution, LedgerEntryKind},
    ws::{ServerMessage, StreamData, Subscription},
};

fn rest() -> RestClient {
    RestClient::new(&std::env::var("CALABI_REST_URL").unwrap_or_else(|_| MAINNET_REST_URL.to_owned())).unwrap()
}

/// A market maker account on mainnet: it always has orders and fills.
fn active_account() -> Address {
    std::env::var("CALABI_ACCOUNT")
        .unwrap_or_else(|_| "0x276c57e99bc2cc04ebb73d055a489cec1b5859e6".to_owned())
        .parse()
        .unwrap()
}

#[tokio::test]
#[ignore = "reads mainnet"]
async fn rest_reads_decode() {
    let client = rest();
    client.healthy().await.unwrap();

    let meta = client.meta().await.unwrap();
    let market_id = meta.markets[0].market_id;
    client.markets().await.unwrap();
    client.market(market_id).await.unwrap();
    client.l2_book(market_id, Some(5)).await.unwrap();
    client
        .candles(market_id, &calabi_client::CandlesQuery::new(CandleResolution::OneHour))
        .await
        .unwrap();

    let account = active_account();
    let page = HistoryQuery {
        limit: Some(50),
        ..HistoryQuery::default()
    };
    client.fees(Some(account)).await.unwrap();
    client.account(account).await.unwrap();
    client.nonces(account).await.unwrap();
    client.orders(account, &page).await.unwrap();
    client.fills(account, &page).await.unwrap();
    client.funding(account, &page).await.unwrap();
    client.history(account, &page, &[]).await.unwrap();

    let kinds = [LedgerEntryKind::Deposit, LedgerEntryKind::Withdrawal];
    let first = client.history(account, &page, &kinds).await.unwrap();
    assert!(first.history.iter().all(|entry| kinds.contains(&entry.kind)));
    if let Some(cursor) = first.next_cursor {
        client.history(account, &page.page(cursor), &kinds).await.unwrap();
    }
}

#[tokio::test]
#[ignore = "reads mainnet"]
async fn errors_carry_the_api_code() {
    let client = rest();
    let market = client.market(u64::MAX).await;
    assert_eq!(code(market), Some(ErrorCode::MarketNotFound));
}

#[tokio::test]
#[ignore = "reads mainnet"]
async fn websocket_snapshots_decode() {
    let account = active_account();
    let url = std::env::var("CALABI_WS_URL").unwrap_or_else(|_| MAINNET_WS_URL.to_owned());
    let mut ws = WsClient::connect(url).await.unwrap();
    ws.subscribe([
        Subscription::Markets,
        Subscription::Market { market_id: 1 },
        Subscription::L2Book {
            market_id: 1,
            nlevels: None,
        },
        Subscription::Candle {
            market_id: 1,
            resolution: CandleResolution::OneMinute,
        },
        Subscription::Account { address: account },
    ])
    .await
    .unwrap();

    let mut snapshots = 0;
    let read = async {
        while let Some(message) = ws.next_message().await {
            match message.unwrap() {
                ServerMessage::Stream { topic, data } => {
                    println!("{topic}: {}", kind(&data));
                    snapshots += 1;
                    if snapshots == 5 {
                        return;
                    }
                }
                ServerMessage::SubscriptionError { error, topic } => panic!("{topic:?}: {error}"),
                _ => {}
            }
        }
    };
    tokio::time::timeout(Duration::from_secs(20), read).await.unwrap();
}

fn code<T>(result: Result<T, Error>) -> Option<ErrorCode> {
    result.err()?.code().cloned()
}

fn kind(data: &StreamData) -> &'static str {
    match data {
        StreamData::Markets(_) => "markets",
        StreamData::Market(_) => "market",
        StreamData::L2Book(_) => "book",
        StreamData::CandleSnapshot(_) => "candle snapshot",
        StreamData::Candle(_) => "candle",
        StreamData::Account(_) => "account",
    }
}
