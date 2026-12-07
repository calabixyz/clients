//! Signed bytes and digests against the chain's golden vectors: one sample of
//! every payload in one fixed envelope. A failure means the encoding changed;
//! fix the encoding, never the vector.

use alloy_primitives::{Address, address};
use calabi_client::{
    ChainId, PrivateKeySigner, Transaction,
    tx::{
        AdjustIsolatedMargin, BindReferrer, CancelByCloid, CancelOrders, ClaimReferralRewards, CreateSubaccount,
        ModifyOrderSize, OrderRequest, Payload, PlaceBracketOrder, PlaceOrder, RegisterTradingKey, RenameTradingKey,
        RequestWithdrawal, RevokeTradingKey, SetLeverage, SetMarginMode, SetPositionTpSl, SetReferralCode,
        SigningScheme, Transfer, Trigger, VaultCompleteWithdraw, VaultDeposit, VaultRequestWithdraw,
    },
    types::{MarginMode, OrderSide},
};
use rust_decimal::dec;

const ACCOUNT: Address = address!("276c57e99bc2cc04ebb73d055a489cec1b5859e6");
const OTHER: Address = address!("40311e55f7770cc1de7330f7345ea87dac6d6ca8");
const TRADING_KEY: Address = address!("8556b912b6430735c890dd9f78fd9e2604175774");
const REFERRER: Address = address!("a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1");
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
        (
            "BindReferrer",
            BindReferrer {
                signature_chain_id: SIGNATURE_CHAIN_ID,
                ..BindReferrer::new(REFERRER)
            }
            .into(),
        ),
        ("VaultDeposit", VaultDeposit { amount: dec!(1000) }.into()),
        (
            "VaultRequestWithdraw",
            VaultRequestWithdraw {
                amount: Some(dec!(250.5)),
            }
            .into(),
        ),
        (
            "VaultCompleteWithdraw",
            VaultCompleteWithdraw { withdrawal_id: 7 }.into(),
        ),
        ("SetReferralCode", SetReferralCode::new("alice").into()),
        (
            "ClaimReferralRewards",
            ClaimReferralRewards {
                signature_chain_id: SIGNATURE_CHAIN_ID,
            }
            .into(),
        ),
    ]
}

/// `(sample, BCS of the envelope, digest the key signs)`.
const GOLDENS: &[(&str, &str, &str)] = &[
    (
        "PlaceOrder",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce990100000100000201000000000000000003302e35010536333930300200012a0000000000000001000000000000000103302e3501053634313030020000",
        "bfd3febfe414455912e6f9db82c7ec3c9a5f3362bc4ce952346ce194ca78044d",
    ),
    (
        "ModifyOrderSize",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010001b12300000000000004302e3235",
        "7f2935b944998e7c73aec0b7a5430915fc8a9305579bae73ad05a52ba351cf9b",
    ),
    (
        "CancelOrders",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000202b123000000000000b2230000000000000000",
        "caac5df3333bb18d8ce0b3d5532ee8038eb24be57a79e3ef916bdaa5ae82eb5e",
    ),
    (
        "CancelByCloid",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010003022a000000000000002b00000000000000",
        "697b3b54d5e998b6489b7d7bbc097c1900dd4b8490c5a7659dbfc341c8164e9b",
    ),
    (
        "SetPositionTpSl",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce990100000100040100000000000000010537303030300004302e30310105363030303001053539353030",
        "f242e394e0847e784ff8c40b9bef8c20adb377ba601992edd6704a002256305c",
    ),
    (
        "PlaceBracketOrder",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000501000000000000000003302e35010536343030300000012b00000000000000010537303030300105373031303000",
        "42c8ebcfea01fa6fcca2d8e6039d2b2b42fabb46d19c90a6c15c7b5a6c2689b7",
    ),
    (
        "AdjustIsolatedMargin",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010006276c57e99bc2cc04ebb73d055a489cec1b5859e60100000000000000052d32352e35",
        "80b2940c30546f2e45403534a786e9374599719ff3836d136534a19eeb7bd35c",
    ),
    (
        "SetLeverage",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010007276c57e99bc2cc04ebb73d055a489cec1b5859e60100000000000000023130",
        "0ed11864bc5e9ecd787833e2cc36e5b20dd84f5efad68427ca40eaac4bd3ea78",
    ),
    (
        "SetMarginMode",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010008276c57e99bc2cc04ebb73d055a489cec1b5859e6010000000000000000",
        "3081978ae5584d2f555c2bdb5441a1b5cc87e62f040bfbca474ad9de0a64e410",
    ),
    (
        "CreateSubaccount",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010009276c57e99bc2cc04ebb73d055a489cec1b5859e6",
        "0a1eea5c26366a31aa9682fd2135cd94a00d5cec5f8f9204597e27141423eb2f",
    ),
    (
        "Transfer",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000a276c57e99bc2cc04ebb73d055a489cec1b5859e640311e55f7770cc1de7330f7345ea87dac6d6ca80000000000000000023235b1a4000000000000",
        "5e1120b4c4d6eff0d59fb1844962796febe09fbfddf0193a0e1064335e42dc1c",
    ),
    (
        "RequestWithdrawal",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000b0000000000000000023235b1a4000000000000",
        "0a5d618273ed287f4338ec9018ed982e97d3b5551a7b5d75e0f6f24540f7d5a7",
    ),
    (
        "RegisterTradingKey",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000c276c57e99bc2cc04ebb73d055a489cec1b5859e68556b912b6430735c890dd9f78fd9e260417577403626f74b1a4000000000000",
        "9b9d345935575b286a8833d55eed577ba92c76a36b6d603bfd7a9ba97e896c0e",
    ),
    (
        "RevokeTradingKey",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000d276c57e99bc2cc04ebb73d055a489cec1b5859e68556b912b6430735c890dd9f78fd9e2604175774b1a4000000000000",
        "b9c245b2b165169b2a49e856a999637442e75d32b10efb9419781e2009d66a75",
    ),
    (
        "RenameTradingKey",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000e276c57e99bc2cc04ebb73d055a489cec1b5859e68556b912b6430735c890dd9f78fd9e260417577405626f742d32b1a4000000000000",
        "b410a3d360c23722f709a29c9b145609dc2e984e1e07203777c26c1fe1fe833c",
    ),
    (
        "BindReferrer",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001000fa1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1b1a4000000000000",
        "49d9a6f0bfea84062a58fd34bb2825241c5f3713d838e9b1378ca969ba6e11b2",
    ),
    (
        "VaultDeposit",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce990100000100100431303030",
        "bf5aeac7b0a06da73fa8594010c38b72467c3caf2ddafb76bccf26685fa19d74",
    ),
    (
        "VaultRequestWithdraw",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010011053235302e35",
        "b5f3dd66a20829a0340812190efe4e0ed924a4716f99875c387bfc08b864fdab",
    ),
    (
        "VaultCompleteWithdraw",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce990100000100120700000000000000",
        "06a27d75e100a8f83abf7c005d15ebfefffdced19288bb3d43cd58b52a1b63cb",
    ),
    (
        "SetReferralCode",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce9901000001001305616c696365",
        "1c5c9804149d1dca7ff6f4775deef49e05617f0fb1df46b10407b5335b2266a2",
    ),
    (
        "ClaimReferralRewards",
        "276c57e99bc2cc04ebb73d055a489cec1b5859e67ba122ce99010000ab1623ce99010000010014b1a4000000000000",
        "0b62ff34d74b1dd64ce91f8c148ad65d206fb21c69c365e2cd3ffa5f50615629",
    ),
];

fn envelope(payload: Payload) -> Transaction {
    Transaction::new(ACCOUNT, payload, ChainId::Mainnet)
        .with_nonce(NONCE)
        .with_expires_at(EXPIRES_AT)
}

#[test]
fn signed_bytes_and_digests_match_the_chain() {
    let samples = samples();
    assert_eq!(samples.len(), GOLDENS.len());
    for ((name, payload), (golden_name, bytes, digest)) in samples.into_iter().zip(GOLDENS) {
        assert_eq!(name, *golden_name);
        let transaction = envelope(payload);
        assert_eq!(
            hex::encode(transaction.signing_bytes().unwrap()),
            *bytes,
            "{name}: bytes"
        );
        assert_eq!(
            hex::encode(transaction.signing_hash().unwrap()),
            *digest,
            "{name}: digest"
        );
        let decoded = Transaction::from_signing_bytes(&hex::decode(bytes).unwrap()).unwrap();
        assert_eq!(decoded, transaction, "{name}: decode");
    }
}

#[test]
fn malformed_bytes_are_refused() {
    let bytes = hex::decode(GOLDENS[0].1).unwrap();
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
fn eip712_payloads_are_the_seven_wallet_payloads() {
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
            "bindReferrer",
            "claimReferralRewards",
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

/// The decimal string is signed as written: `0.50` is not `0.5`.
#[test]
fn decimals_keep_their_scale() {
    let half = envelope(VaultDeposit { amount: dec!(0.5) }.into());
    let half_padded = envelope(VaultDeposit { amount: dec!(0.50) }.into());
    assert_ne!(half.signing_bytes().unwrap(), half_padded.signing_bytes().unwrap());
    assert!(hex::encode(half_padded.signing_bytes().unwrap()).ends_with("04302e3530"));
}

/// `null` is written as the string `"0"`.
#[test]
fn whole_vault_withdrawal_signs_zero() {
    let all = envelope(VaultRequestWithdraw { amount: None }.into());
    assert!(hex::encode(all.signing_bytes().unwrap()).ends_with("110130"));
}
