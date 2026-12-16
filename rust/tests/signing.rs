//! Signed bytes and digests against the chain's golden vectors
//! (`testdata/vectors/chain_goldens.json`): one sample of every payload in one
//! fixed envelope. A failure means the encoding changed: fix the encoding,
//! never the vector.

use std::{fs, path::Path};

use alloy_primitives::{Address, B256, Bytes, address};
use calabi_client::{
    ChainId, PrivateKeySigner, Transaction,
    tx::{
        AdjustIsolatedMargin, CancelByCloid, CancelOrders, CreateSubaccount, ModifyOrderSize, OrderRequest, Payload,
        PlaceBracketOrder, PlaceOrder, RegisterTradingKey, RenameTradingKey, RequestWithdrawal, RevokeTradingKey,
        SetLeverage, SetMarginMode, SetPositionTpSl, SigningScheme, Transfer, Trigger,
    },
    types::{MarginMode, OrderSide},
};
use rust_decimal::{Decimal, dec};
use serde::Deserialize;

const ACCOUNT: Address = address!("276c57e99bc2cc04ebb73d055a489cec1b5859e6");
const OTHER: Address = address!("40311e55f7770cc1de7330f7345ea87dac6d6ca8");
const TRADING_KEY: Address = address!("8556b912b6430735c890dd9f78fd9e2604175774");
const NONCE: u64 = 1_760_100_000_123;
const EXPIRES_AT: u64 = 1_760_100_030_123;
/// The `signatureChainId` the chain's golden vectors were signed with.
const SIGNATURE_CHAIN_ID: u64 = 42161;

fn samples() -> Vec<(&'static str, Payload)> {
    vec![
        (
            "PlaceOrder",
            PlaceOrder {
                orders: vec![
                    OrderRequest::limit(1, OrderSide::Buy, dec!(0.5), dec!(63900))
                        .post_only()
                        .client_order_id(42),
                    OrderRequest::limit(1, OrderSide::Sell, dec!(0.5), dec!(64100)).post_only(),
                ],
            }
            .into(),
        ),
        (
            "ModifyOrderSize",
            ModifyOrderSize {
                order_id: 9137,
                size: dec!(0.25),
            }
            .into(),
        ),
        ("CancelOrders", CancelOrders::ids([9137, 9138]).into()),
        (
            "CancelByCloid",
            CancelByCloid {
                client_order_ids: vec![42, 43],
            }
            .into(),
        ),
        (
            "SetPositionTpSl",
            SetPositionTpSl {
                market_id: 1,
                take_profit: Some(Trigger::market(dec!(70000), dec!(0.01))),
                stop_loss: Some(Trigger::limit(dec!(60000), dec!(59500))),
            }
            .into(),
        ),
        (
            "PlaceBracketOrder",
            PlaceBracketOrder {
                order: OrderRequest::limit(1, OrderSide::Buy, dec!(0.5), dec!(64000)).client_order_id(43),
                take_profit: Some(Trigger::limit(dec!(70000), dec!(70100))),
                stop_loss: None,
            }
            .into(),
        ),
        (
            "AdjustIsolatedMargin",
            AdjustIsolatedMargin {
                account: ACCOUNT,
                market_id: 1,
                amount: dec!(-25.5),
            }
            .into(),
        ),
        (
            "SetLeverage",
            SetLeverage {
                account: ACCOUNT,
                market_id: 1,
                leverage: dec!(10),
            }
            .into(),
        ),
        (
            "SetMarginMode",
            SetMarginMode {
                account: ACCOUNT,
                market_id: 1,
                margin_mode: MarginMode::Cross,
            }
            .into(),
        ),
        ("CreateSubaccount", CreateSubaccount { account: ACCOUNT }.into()),
        (
            "Transfer",
            Transfer {
                signature_chain_id: SIGNATURE_CHAIN_ID,
                ..Transfer::usdc(ACCOUNT, OTHER, dec!(25))
            }
            .into(),
        ),
        (
            "RequestWithdrawal",
            RequestWithdrawal {
                signature_chain_id: SIGNATURE_CHAIN_ID,
                ..RequestWithdrawal::usdc(dec!(25))
            }
            .into(),
        ),
        (
            "RegisterTradingKey",
            RegisterTradingKey {
                signature_chain_id: SIGNATURE_CHAIN_ID,
                ..RegisterTradingKey::new(ACCOUNT, TRADING_KEY, "bot")
            }
            .into(),
        ),
        (
            "RevokeTradingKey",
            RevokeTradingKey {
                signature_chain_id: SIGNATURE_CHAIN_ID,
                ..RevokeTradingKey::new(ACCOUNT, TRADING_KEY)
            }
            .into(),
        ),
        (
            "RenameTradingKey",
            RenameTradingKey {
                signature_chain_id: SIGNATURE_CHAIN_ID,
                ..RenameTradingKey::new(ACCOUNT, TRADING_KEY, "bot-2")
            }
            .into(),
        ),
    ]
}

/// One golden vector of `testdata/vectors/chain_goldens.json`.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Golden {
    name: String,
    payload: Payload,
    signing_bytes: Bytes,
    signing_hash: B256,
}

/// The chain's golden vectors, in the same order as `samples()`.
fn goldens() -> Vec<Golden> {
    #[derive(Deserialize)]
    struct File {
        vectors: Vec<Golden>,
    }
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("../testdata/vectors/chain_goldens.json");
    let file: File = serde_json::from_str(&fs::read_to_string(path).unwrap()).unwrap();
    file.vectors
}

fn envelope(payload: Payload) -> Transaction {
    Transaction::new(ACCOUNT, payload, ChainId::Mainnet)
        .with_nonce(NONCE)
        .with_expires_at(EXPIRES_AT)
}

#[test]
fn signed_bytes_and_digests_match_the_chain() {
    let samples = samples();
    let goldens = goldens();
    assert_eq!(samples.len(), goldens.len());
    for ((name, payload), golden) in samples.into_iter().zip(goldens) {
        assert_eq!(golden.name.to_lowercase(), name.to_lowercase());
        // The payload built here and the payload read from the golden's JSON
        // must both give the chain's bytes.
        assert_eq!(payload, golden.payload, "{name}: JSON payload");
        let transaction = envelope(payload);
        assert_eq!(
            transaction.signing_bytes().unwrap(),
            golden.signing_bytes,
            "{name}: bytes"
        );
        assert_eq!(
            transaction.signing_hash().unwrap(),
            golden.signing_hash,
            "{name}: digest"
        );
        let decoded = Transaction::from_signing_bytes(&golden.signing_bytes).unwrap();
        assert_eq!(decoded, transaction, "{name}: decode");
    }
}

#[test]
fn malformed_bytes_are_refused() {
    let bytes = goldens()[0].signing_bytes.to_vec();
    let error = |bytes: &[u8]| Transaction::from_signing_bytes(bytes).unwrap_err().to_string();

    assert!(error(&bytes[..36]).contains("truncated"));
    let mut chain = bytes.clone();
    chain[36] = 2;
    assert!(error(&chain).contains("chain id"));
    let mut version = bytes.clone();
    version[37] = 1;
    assert!(error(&version).contains("payload version"));
    let mut trailing = bytes;
    trailing.push(0);
    assert!(Transaction::from_signing_bytes(&trailing).is_err());
}

/// The variant index follows the version byte at offset 37.
#[test]
fn variant_index_is_the_declaration_order() {
    for (index, (name, payload)) in samples().into_iter().enumerate() {
        let bytes = envelope(payload).signing_bytes().unwrap();
        assert_eq!(bytes[37], 0, "{name}: payload version");
        assert_eq!(usize::from(bytes[38]), index, "{name}: variant index");
    }
}

#[test]
fn eip712_payloads_are_the_five_wallet_payloads() {
    let eip712: Vec<&str> = samples()
        .iter()
        .filter(|(_, payload)| payload.signing_scheme() == SigningScheme::Eip712)
        .map(|(_, payload)| payload.kind())
        .collect();
    assert_eq!(
        eip712,
        [
            "transfer",
            "requestWithdrawal",
            "registerTradingKey",
            "revokeTradingKey",
            "renameTradingKey",
        ]
    );
}

#[test]
fn a_signed_transaction_recovers_its_signer() {
    let signer = PrivateKeySigner::random();
    for (name, payload) in samples() {
        let signed = Transaction::new(signer.address(), payload, ChainId::Testnet)
            .sign(&signer)
            .unwrap();
        assert_eq!(signed.signer().unwrap(), signer.address(), "{name}");
    }
}

/// Decimals are canonicalized on serialization and signing: trailing fractional
/// zeros and `-0` are stripped so BCS, EIP-712 and JSON always agree.
#[test]
fn decimals_are_canonicalized() {
    let adjust = |amount| {
        envelope(
            AdjustIsolatedMargin {
                account: ACCOUNT,
                market_id: 1,
                amount,
            }
            .into(),
        )
    };
    let half = adjust(dec!(0.5));
    let half_padded = adjust(dec!(0.50));
    let half_new = adjust(Decimal::new(50, 2));
    assert_eq!(half.signing_bytes().unwrap(), half_padded.signing_bytes().unwrap());
    assert_eq!(half.signing_bytes().unwrap(), half_new.signing_bytes().unwrap());
    assert_eq!(half.signing_hash().unwrap(), half_padded.signing_hash().unwrap());
    assert!(hex::encode(half_padded.signing_bytes().unwrap()).ends_with("03302e35"));
    assert_eq!(
        serde_json::to_value(&half_padded.payload).unwrap(),
        serde_json::json!({
            "adjustIsolatedMargin": {
                "account": ACCOUNT,
                "marketId": 1,
                "amount": "0.5",
            }
        })
    );

    let hundred = adjust(dec!(100));
    let hundred_padded = adjust(dec!(100.00));
    assert_eq!(
        hundred.signing_bytes().unwrap(),
        hundred_padded.signing_bytes().unwrap()
    );
    assert_eq!(
        serde_json::to_value(&hundred_padded.payload).unwrap()["adjustIsolatedMargin"]["amount"],
        "100"
    );

    let zero = adjust(Decimal::ZERO);
    let zero_padded = adjust(dec!(0.000));
    let neg_zero = adjust(-Decimal::ZERO);
    assert_eq!(zero.signing_bytes().unwrap(), zero_padded.signing_bytes().unwrap());
    assert_eq!(zero.signing_bytes().unwrap(), neg_zero.signing_bytes().unwrap());
    assert_eq!(
        serde_json::to_value(&neg_zero.payload).unwrap()["adjustIsolatedMargin"]["amount"],
        "0"
    );

    // Non-canonical BCS decimal bytes are rejected on decode.
    let mut non_canonical_bytes = half.signing_bytes().unwrap();
    let len = non_canonical_bytes.len();
    non_canonical_bytes.truncate(len - 4);
    non_canonical_bytes.extend_from_slice(&[4, b'0', b'.', b'5', b'0']);
    assert!(Transaction::from_signing_bytes(&non_canonical_bytes).is_err());

    // EIP-712 payloads canonicalize amounts in typed data, BCS and JSON alike.
    let withdraw = envelope(
        RequestWithdrawal {
            signature_chain_id: SIGNATURE_CHAIN_ID,
            ..RequestWithdrawal::usdc(dec!(2.5))
        }
        .into(),
    );
    let withdraw_padded = envelope(
        RequestWithdrawal {
            signature_chain_id: SIGNATURE_CHAIN_ID,
            ..RequestWithdrawal::usdc(dec!(2.50))
        }
        .into(),
    );
    assert_eq!(
        withdraw.signing_hash().unwrap(),
        withdraw_padded.signing_hash().unwrap()
    );
    assert_eq!(
        withdraw.signing_bytes().unwrap(),
        withdraw_padded.signing_bytes().unwrap()
    );
    assert_eq!(
        serde_json::to_value(&withdraw_padded.payload).unwrap()["requestWithdrawal"]["amount"],
        "2.5"
    );

    let transfer = envelope(
        Transfer {
            signature_chain_id: SIGNATURE_CHAIN_ID,
            ..Transfer::usdc(ACCOUNT, OTHER, dec!(100))
        }
        .into(),
    );
    let transfer_padded = envelope(
        Transfer {
            signature_chain_id: SIGNATURE_CHAIN_ID,
            ..Transfer::usdc(ACCOUNT, OTHER, dec!(100.00))
        }
        .into(),
    );
    assert_eq!(
        transfer.signing_hash().unwrap(),
        transfer_padded.signing_hash().unwrap()
    );
    assert_eq!(
        transfer.signing_bytes().unwrap(),
        transfer_padded.signing_bytes().unwrap()
    );
    assert_eq!(
        serde_json::to_value(&transfer_padded.payload).unwrap()["transfer"]["amount"],
        "100"
    );
}
