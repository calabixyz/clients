# calabi-client

Rust client for the [Calabi](https://calabi.xyz) exchange: the REST API, the
WebSocket feed, and the signing of transactions.

```toml
[dependencies]
calabi-client = { git = "https://github.com/<org>/<repo>" }
rust_decimal = "1"
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
```

## Features

| Feature | Default | Adds |
|---------|---------|------|
| `rest`  | yes | `RestClient` (reqwest, rustls) |
| `ws`    | yes | `WsClient` (tokio-tungstenite, rustls) |

Without them the crate still builds every payload, signs it, and types every
REST and WebSocket message, for use with another HTTP or WebSocket stack.

## Place an order

```rust
use calabi_client::{
    ChainId, PrivateKeySigner, RestClient, Transaction,
    tx::{OrderRequest, PlaceOrder},
    types::OrderSide,
};
use rust_decimal::dec;

let signer: PrivateKeySigner = "0x…".parse()?;
let client = RestClient::mainnet();

let order = OrderRequest::limit(1, OrderSide::Buy, dec!(0.01), dec!(60000))
    .post_only()
    .client_order_id(7);
let committed = Transaction::new(signer.address(), PlaceOrder::single(order), ChainId::Mainnet)
    .sign(&signer)?
    .submit(&client)
    .await?;
```

`submit` waits for the final outcome, at most about 10 seconds:

- `Ok(CommittedTransaction)`: the transaction committed. Its `result` holds
  per-order outcomes, including soft rejections such as a post-only order that
  would cross.
- `Err(Error::Failed(_))`: the transaction committed but its payload failed,
  for example `insufficientMargin`. The nonce is used.
- `Err(Error::Api(_))`: nothing happened. `transactionNotIncluded` means no
  answer by the deadline: the transaction can still execute until it expires.
  Submit the same `SignedTransaction` again to get its outcome. Do not sign a
  new one.

## Accounts, signers and nonces

- `account` is the account the transaction acts for: the wallet address
  (subaccount 0) or a subaccount address.
- The signer is the account's owner or a trading key the owner registered
  (`RegisterTradingKey`). A trading key signs for the owner and all of its
  subaccounts. Trading keys, withdrawals, transfers and referral claims use
  EIP-712, so a wallet can show what it signs. The owner must sign
  `RegisterTradingKey`, `RevokeTradingKey`, `RenameTradingKey`, `BindReferrer`
  and `ClaimReferralRewards` itself.
- The EIP-712 payloads carry `signature_chain_id`, the `chainId` of the
  typed-data domain. A wallet sets it to the network it is connected to. It
  affects only the signature: no funds move on that network. The
  constructors use `DEFAULT_SIGNATURE_CHAIN_ID` (`0`, no network).
- Nonces are per signer. `Transaction::new` takes the current unix time in
  milliseconds, and never repeats a nonce within one process. If two processes
  sign with the same key, give them separate nonces with `with_nonce`.
- Decimals are signed as written: `dec!(0.5)` and `dec!(0.50)` give different
  signatures. Both are valid.

## Stream

```rust
use calabi_client::{WsClient, ws::{ServerMessage, Subscription}};

let mut ws = WsClient::connect_mainnet().await?;
ws.subscribe([Subscription::L2Book { market_id: 1, nlevels: Some(5) }]).await?;
while let Some(message) = ws.next_message().await {
    if let ServerMessage::Stream { topic, data } = message? {
        println!("{topic}: {data:?}");
    }
}
```

Each topic sends a snapshot first, then live frames in ledger order. Replace
the topic's state with every snapshot (after a subscribe, a `resync` or a
reconnect). After a reconnect, subscribe again.

## Examples

```sh
cargo run --example stream
CALABI_PRIVATE_KEY=0x… cargo run --example place_order
```

## Tests

```sh
cargo test                              # offline
cargo test --test live -- --ignored     # read-only checks against mainnet
```

The offline tests check the signed bytes and digests of every payload against
the chain's golden vectors. They also decode the server's golden JSON fixtures
and encode them back.

## Test vectors for other implementations

`tests/vectors/` holds language-neutral JSON for anyone who writes a client:

- `transactions.json`: complete signed requests, one or more per payload,
  signed by a public test key (account 0 of Anvil and Hardhat; never fund
  it). Each vector has the request body, the signed bytes and the digest. An
  EIP-712 vector also has the `eth_signTypedData_v4` document and the type
  hash, domain separator and struct hash. ECDSA signatures are deterministic
  (RFC 6979), so a correct implementation reproduces each signature exactly.
- `encoding.json`: the BCS bytes of single fields and structs: enums,
  decimals, options, addresses, UTF-8 strings.

The signed bytes are a 37-byte header, then the payload:

| Offset | Bytes | Field |
|--------|-------|-------|
| 0  | 20 | account |
| 20 | 8  | nonce, u64 little endian |
| 28 | 8  | expiresAt, u64 little endian |
| 36 | 1  | chain id: `1` mainnet, `0` other chains |
| 37 | 1  | payload version, `0` |
| 38 | …  | payload: variant index (ULEB128), then its fields in order |

`Transaction::from_signing_bytes` reads them back.
