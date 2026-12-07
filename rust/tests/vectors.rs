//! Test vectors in `testdata/vectors/`, usable by any implementation:
//!
//! - `transactions.json`: complete signed requests by a public test key
//!   (account 0 of Anvil and Hardhat; never fund it), with the signed bytes,
//!   the digest and, for EIP-712 payloads, the typed data a wallet signs.
//! - `encoding.json`: the BCS bytes of single fields and structs.
//!
//! The vectors were produced by the chain's own implementation. Never edit one
//! to make a test pass.

use std::{fs, path::Path};

use alloy_dyn_abi::TypedData;
use alloy_primitives::{Address, B256, Bytes, keccak256};
use calabi_client::{
    PrivateKeySigner, SignedTransaction, Transaction,
    tx::{
        AdjustIsolatedMargin, CancelOrders, DEFAULT_SIGNATURE_CHAIN_ID, OrderRequest, OrderType, Payload, PlaceOrder,
        RegisterTradingKey, SetPositionTpSl, SetReferralCode, SigningScheme, Transfer, Trigger, TriggerExecution,
        VaultDeposit, VaultRequestWithdraw,
    },
    types::{MarginMode, OrderSide, TimeInForce},
};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use serde_json::Value;

fn load<T: DeserializeOwned>(name: &str) -> T {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../testdata/vectors")
        .join(name);
    serde_json::from_str(&fs::read_to_string(path).unwrap()).unwrap()
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct TransactionVectors {
    private_key: String,
    signer: Address,
    eip191_prefix: B256,
    vectors: Vec<TransactionVector>,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct TransactionVector {
    name: String,
    scheme: String,
    request: Value,
    signing_bytes: Bytes,
    signing_hash: B256,
    typed_data: Option<Value>,
    eip712: Option<Eip712Parts>,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Eip712Parts {
    encode_type: String,
    type_hash: B256,
    domain_separator: B256,
    struct_hash: B256,
}

impl TransactionVector {
    fn signed(&self) -> SignedTransaction {
        serde_json::from_value(self.request.clone()).unwrap_or_else(|error| panic!("{}: {error}", self.name))
    }
}

#[test]
fn eip191_prefix() {
    let vectors: TransactionVectors = load("transactions.json");
    assert_eq!(keccak256("Calabi::SigningTransaction"), vectors.eip191_prefix);
}

#[test]
fn requests_encode_as_sent() {
    let vectors: TransactionVectors = load("transactions.json");
    for vector in &vectors.vectors {
        assert_eq!(
            serde_json::to_value(vector.signed()).unwrap(),
            vector.request,
            "{}",
            vector.name
        );
    }
}

#[test]
fn signing_bytes_and_hash() {
    let vectors: TransactionVectors = load("transactions.json");
    for vector in &vectors.vectors {
        let transaction = vector.signed().unsigned();
        let scheme = match transaction.payload.signing_scheme() {
            SigningScheme::Eip191 => "eip191",
            SigningScheme::Eip712 => "eip712",
        };
        assert_eq!(scheme, vector.scheme, "{}", vector.name);
        assert_eq!(
            transaction.signing_bytes().unwrap(),
            vector.signing_bytes,
            "{}",
            vector.name
        );
        assert_eq!(
            transaction.signing_hash().unwrap(),
            vector.signing_hash,
            "{}",
            vector.name
        );
    }
}

/// The signed bytes alone rebuild the whole transaction.
#[test]
fn signing_bytes_decode_to_the_transaction() {
    let vectors: TransactionVectors = load("transactions.json");
    for vector in &vectors.vectors {
        let decoded = Transaction::from_signing_bytes(&vector.signing_bytes).unwrap();
        assert_eq!(decoded, vector.signed().unsigned(), "{}", vector.name);
    }
}

/// ECDSA signatures are deterministic (RFC 6979): signing again gives the
/// same request, byte for byte.
#[test]
fn signatures_are_reproducible() {
    let vectors: TransactionVectors = load("transactions.json");
    let key: PrivateKeySigner = vectors.private_key.parse().unwrap();
    assert_eq!(key.address(), vectors.signer);
    for vector in &vectors.vectors {
        let signed = vector.signed().unsigned().sign(&key).unwrap();
        assert_eq!(
            serde_json::to_value(&signed).unwrap(),
            vector.request,
            "{}",
            vector.name
        );
        assert_eq!(signed.signer().unwrap(), vectors.signer, "{}", vector.name);
    }
}

/// The constructors' default `signatureChainId` is one the chain accepts.
#[test]
fn default_signature_chain_id_is_accepted() {
    let vectors: TransactionVectors = load("transactions.json");
    let vector = vectors
        .vectors
        .iter()
        .find(|vector| vector.name == "transfer, signed without a wallet")
        .unwrap();
    let Payload::Transfer(transfer) = vector.signed().payload else {
        panic!("not a transfer");
    };
    assert_eq!(transfer.signature_chain_id, DEFAULT_SIGNATURE_CHAIN_ID);
    assert_eq!(transfer, Transfer::usdc(transfer.from, transfer.to, transfer.amount));
}

/// The typed data hashes to the digest the key signs, through a generic
/// EIP-712 implementation, as a wallet would hash it.
#[test]
fn typed_data_hashes_to_the_signing_hash() {
    let vectors: TransactionVectors = load("transactions.json");
    for vector in vectors.vectors.iter().filter(|vector| vector.scheme == "eip712") {
        let name = &vector.name;
        let typed: TypedData = serde_json::from_value(vector.typed_data.clone().unwrap()).unwrap();
        let parts = vector.eip712.as_ref().unwrap();

        assert_eq!(typed.encode_type().unwrap(), parts.encode_type, "{name}");
        assert_eq!(keccak256(&parts.encode_type), parts.type_hash, "{name}");
        assert_eq!(typed.type_hash().unwrap(), parts.type_hash, "{name}");
        assert_eq!(typed.domain().separator(), parts.domain_separator, "{name}");
        assert_eq!(typed.hash_struct().unwrap(), parts.struct_hash, "{name}");

        let mut preimage = vec![0x19, 0x01];
        preimage.extend_from_slice(parts.domain_separator.as_slice());
        preimage.extend_from_slice(parts.struct_hash.as_slice());
        assert_eq!(keccak256(&preimage), vector.signing_hash, "{name}");
        assert_eq!(typed.eip712_signing_hash().unwrap(), vector.signing_hash, "{name}");
    }
}

#[derive(Deserialize)]
struct EncodingVector {
    #[serde(rename = "type")]
    type_name: String,
    json: Value,
    bcs: Bytes,
}

fn check<T>(vector: &EncodingVector)
where
    T: Serialize + DeserializeOwned + PartialEq + std::fmt::Debug,
{
    let context = format!("{} {}", vector.type_name, vector.json);
    let value: T = serde_json::from_value(vector.json.clone()).expect(&context);
    assert_eq!(calabi_bcs::to_bytes(&value).unwrap(), vector.bcs, "{context}: encode");
    let decoded: T = calabi_bcs::from_bytes(&vector.bcs).expect(&context);
    assert_eq!(decoded, value, "{context}: decode");
    assert_eq!(serde_json::to_value(&decoded).unwrap(), vector.json, "{context}: json");
}

#[test]
fn field_encodings() {
    #[derive(Deserialize)]
    struct Vectors {
        vectors: Vec<EncodingVector>,
    }
    let vectors: Vectors = load("encoding.json");
    for vector in &vectors.vectors {
        match vector.type_name.as_str() {
            "OrderSide" => check::<OrderSide>(vector),
            "TimeInForce" => check::<TimeInForce>(vector),
            "MarginMode" => check::<MarginMode>(vector),
            "TriggerExecution" => check::<TriggerExecution>(vector),
            "Trigger" => check::<Trigger>(vector),
            "OrderType" => check::<OrderType>(vector),
            "OrderRequest" => check::<OrderRequest>(vector),
            "PlaceOrder" => check::<PlaceOrder>(vector),
            "CancelOrders" => check::<CancelOrders>(vector),
            "SetPositionTpSl" => check::<SetPositionTpSl>(vector),
            "VaultDeposit" => check::<VaultDeposit>(vector),
            "AdjustIsolatedMargin" => check::<AdjustIsolatedMargin>(vector),
            "VaultRequestWithdraw" => check::<VaultRequestWithdraw>(vector),
            "RegisterTradingKey" => check::<RegisterTradingKey>(vector),
            "SetReferralCode" => check::<SetReferralCode>(vector),
            "Payload" => check::<Payload>(vector),
            other => panic!("no test for type {other}"),
        }
    }
}
