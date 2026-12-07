//! Every fixture in `testdata/fixtures/` is a golden JSON file of the server.
//! Each one must decode, and encode back to the same JSON: a field the client
//! types lack shows up as a difference.

use std::{fs, path::Path};

use calabi_client::{
    ErrorCode, ErrorDetails, ExchangeErrorView, SignedTransaction,
    invite::InviteRedeemRequest,
    types::{
        AccountState, ApiVersionResponse, CandleBar, CandlesResponse, FeeTierView, FeesResponse, FillView,
        FillsResponse, FundingPaymentView, FundingResponse, InviteCodeView, InviteCodesResponse, InviteRedeemResponse,
        L2Book, LeaderboardResponse, LedgerResponse, MarketConfig, MarketState, MarketsResponse, MetaResponse,
        OrderHistoryEntry, OrderView, OrdersResponse, PortfolioRange, PortfolioResponse, PositionView,
        RefereesResponse, ReferralCodeView, ReferralConfigView, ReferralSummary, SignerNonces, TransactionOutcome,
        VaultAccountResponse, VaultResponse, WhitelistStatus,
    },
    ws::{AccountFrame, ClientMessage, OrderUpdateStatus, ServerMessage, StreamData, Subscription, Topic},
};
use serde::{Serialize, de::DeserializeOwned};
use serde_json::Value;

fn fixture(name: &str) -> Value {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../testdata/fixtures")
        .join(format!("{name}.json"));
    serde_json::from_str(&fs::read_to_string(&path).unwrap()).unwrap()
}

/// Decodes the fixture as `T` and checks that it encodes back to the same JSON.
fn round_trip<T: Serialize + DeserializeOwned>(name: &str) -> T {
    let json = fixture(name);
    let value: T = serde_json::from_value(json.clone()).unwrap_or_else(|error| panic!("{name}: {error}"));
    assert_eq!(serde_json::to_value(&value).unwrap(), json, "{name}");
    value
}

#[test]
fn rest_responses() {
    round_trip::<ApiVersionResponse>("api_version_response");
    round_trip::<MetaResponse>("meta_response");
    round_trip::<MarketConfig>("market_config");
    round_trip::<FeeTierView>("fee_tier");
    round_trip::<MarketsResponse>("markets_response");
    round_trip::<MarketState>("market_state");
    round_trip::<L2Book>("l2_book");
    round_trip::<CandlesResponse>("candles_response");
    round_trip::<CandleBar>("candle_bar");
    round_trip::<FeesResponse>("fees_response");
    round_trip::<AccountState>("account_state");
    round_trip::<PositionView>("position_view");
    round_trip::<OrderView>("order_view");
    round_trip::<WhitelistStatus>("whitelist_status");
    round_trip::<SignerNonces>("signer_nonces");
    round_trip::<SignerNonces>("signer_nonces_empty");
    round_trip::<OrdersResponse>("orders_response");
    round_trip::<OrderHistoryEntry>("order_history_entry");
    round_trip::<FillsResponse>("fills_response");
    round_trip::<FillView>("fill_view");
    round_trip::<FundingResponse>("funding_response");
    round_trip::<FundingPaymentView>("funding_payment_view");
    round_trip::<LedgerResponse>("ledger_response");
    round_trip::<PortfolioResponse>("portfolio_response");
    round_trip::<PortfolioResponse>("portfolio_response_no_account");
    round_trip::<Vec<PortfolioRange>>("portfolio_ranges");
    round_trip::<ReferralConfigView>("referral_config");
    round_trip::<ReferralCodeView>("referral_code");
    round_trip::<ReferralSummary>("referral_summary");
    round_trip::<RefereesResponse>("referees_response");
    round_trip::<InviteCodeView>("invite_code");
    round_trip::<InviteCodesResponse>("invite_codes_response");
    round_trip::<InviteRedeemResponse>("invite_redeem_response");
    round_trip::<VaultResponse>("vault_response");
    round_trip::<VaultAccountResponse>("vault_account_response");
    round_trip::<LeaderboardResponse>("leaderboard_response");
}

#[test]
fn transaction_outcomes() {
    let outcomes = round_trip::<Vec<TransactionOutcome>>("transaction_results");
    assert!(
        outcomes
            .iter()
            .all(|outcome| matches!(outcome, TransactionOutcome::Ok(_)))
    );

    let TransactionOutcome::Err(details) = round_trip::<TransactionOutcome>("submit_err") else {
        panic!("submit_err is not an err outcome");
    };
    assert!(details.hash.is_some());

    let TransactionOutcome::Err(details) = round_trip::<TransactionOutcome>("submit_not_included") else {
        panic!("submit_not_included is not an err outcome");
    };
    assert_eq!(details.error.code, ErrorCode::TransactionNotIncluded);
}

#[test]
fn every_error_code_is_known() {
    let details = round_trip::<Vec<ErrorDetails>>("error_codes");
    let errors = round_trip::<Vec<ExchangeErrorView>>("exchange_errors");
    let codes = details
        .iter()
        .map(|detail| &detail.error.code)
        .chain(errors.iter().map(|error| &error.code));
    for code in codes {
        assert!(!matches!(code, ErrorCode::Other(_)), "unknown code {code}");
    }
    round_trip::<Value>("error_body");
}

/// The request bodies the client sends must be the server's JSON exactly.
#[test]
fn requests_encode_as_the_server_expects() {
    let requests = round_trip::<Vec<SignedTransaction>>("transaction_requests");
    assert_eq!(requests.len(), 21, "one request per user payload");
    round_trip::<InviteRedeemRequest>("invite_redeem_request");
    round_trip::<ClientMessage>("ws_client_subscribe");
    round_trip::<ClientMessage>("ws_client_unsubscribe");
    round_trip::<ClientMessage>("ws_client_ping");
    round_trip::<Vec<Subscription>>("ws_subscriptions");
}

#[test]
fn invite_codes_request_encodes_as_the_server_expects() {
    use alloy_primitives::{Signature, hex};
    use calabi_client::invite::{InviteCodeAction, request_message};

    // The fixture's signature is a placeholder; only the field layout is checked.
    let json = fixture("invite_codes_request");
    let wallet = json["wallet"].as_str().unwrap().parse().unwrap();
    let code = json["code"].as_str();
    let issued_at = json["issuedAt"].as_u64().unwrap();
    let signer = calabi_client::PrivateKeySigner::random();
    let request = calabi_client::invite::InviteCodesRequest::sign(
        &signer,
        InviteCodeAction::Cancel,
        wallet,
        code,
        calabi_client::ChainId::Mainnet,
        issued_at,
    )
    .unwrap();
    let mut encoded = serde_json::to_value(&request).unwrap();
    encoded["signature"] = json["signature"].clone();
    assert_eq!(encoded, json);

    let message = request_message(
        InviteCodeAction::Cancel,
        wallet,
        code,
        calabi_client::ChainId::Mainnet,
        issued_at,
    );
    let signature = Signature::try_from(hex::decode(&request.signature).unwrap().as_slice()).unwrap();
    assert_eq!(signature.recover_address_from_msg(message).unwrap(), signer.address());
}

#[test]
fn account_frames() {
    let frames = round_trip::<Vec<AccountFrame>>("ws_account_frames");
    assert!(matches!(frames[0], AccountFrame::AccountState(_)));
    round_trip::<Vec<OrderUpdateStatus>>("ws_order_update_statuses");
}

#[test]
fn server_messages() {
    for name in [
        "ws_server_connected",
        "ws_server_subscribed",
        "ws_server_unsubscribed",
        "ws_server_pong",
        "ws_server_error",
        "ws_server_rate_limited",
        "ws_server_subscription_error",
        "ws_server_resync",
    ] {
        round_trip::<ServerMessage>(name);
    }
}

#[test]
fn stream_frames_are_typed_by_topic() {
    let data = |name| match round_trip::<ServerMessage>(name) {
        ServerMessage::Stream { data, .. } => data,
        other => panic!("{name}: {other:?}"),
    };
    assert!(matches!(data("ws_stream_markets"), StreamData::Markets(_)));
    assert!(matches!(data("ws_stream_l2_book"), StreamData::L2Book(_)));
    assert!(matches!(
        data("ws_stream_candle_snapshot"),
        StreamData::CandleSnapshot(_)
    ));
    assert!(matches!(data("ws_stream_account"), StreamData::Account(_)));
}

#[test]
fn topics_match_subscriptions() {
    let subscriptions: Vec<Subscription> = serde_json::from_value(fixture("ws_subscriptions")).unwrap();
    for subscription in subscriptions {
        let topic = subscription.topic();
        assert_eq!(topic.to_string().parse::<Topic>().unwrap(), topic);
    }
    assert_eq!(
        Subscription::L2Book {
            market_id: 1,
            nlevels: None
        }
        .topic()
        .to_string(),
        "l2Book::1::10"
    );
}
