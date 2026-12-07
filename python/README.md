# calabi-client

Python client for the [Calabi](https://calabi.xyz) exchange: the REST API, the
WebSocket feed, and the signing of transactions.

```sh
pip install calabi-client
```

Python 3.11 or later. The package is typed (`py.typed`) and async (`httpx`,
`websockets`). BCS comes from [`calabi-bcs`](https://pypi.org/project/calabi-bcs/).

## Place an order

```python
from decimal import Decimal

from eth_account import Account

from calabi_client import ChainId, RestClient, Transaction
from calabi_client.tx import OrderRequest, PlaceOrder
from calabi_client.types import OrderSide

signer = Account.from_key("0x…")
order = (
    OrderRequest.limit(0, OrderSide.BUY, Decimal("0.01"), Decimal("40000"))
    .post_only()
    .with_client_order_id(7)
)
signed = Transaction.new(signer.address, PlaceOrder.single(order), ChainId.MAINNET).sign(signer)

async with RestClient() as client:
    committed = await client.submit(signed)
```

`submit` waits for the final outcome, at most about 10 seconds:

- It returns a `CommittedTransaction`: the transaction committed. Its `result`
  holds per-order outcomes, including soft rejections such as a post-only
  order that would cross.
- It raises `TransactionFailedError`: the transaction committed but its
  payload failed, for example `insufficientMargin`. The nonce is used.
- It raises `ApiError`: nothing happened. `transactionNotIncluded` means no
  answer by the deadline: the transaction can still execute until it expires.
  Submit the same `SignedTransaction` again to get its outcome. Do not sign a
  new one.

`ApiError.code` is the server's error code (`ErrorCode`). With `rateLimited`,
`retry_after` is the wait in seconds.

## Accounts, signers and nonces

- `account` is the account the transaction acts for: the wallet address
  (subaccount 0) or a subaccount address.
- The signer is the account's owner or a trading key the owner registered
  (`RegisterTradingKey`). A trading key signs for the owner and all of its
  subaccounts. Trading keys, withdrawals, transfers and referral claims use
  EIP-712, so a wallet can show what it signs. The owner must sign
  `RegisterTradingKey`, `RevokeTradingKey`, `RenameTradingKey`, `BindReferrer`
  and `ClaimReferralRewards` itself.
- A signer is anything with `sign_message`, such as an `eth_account`
  `LocalAccount`. For a wallet, `Transaction.typed_data()` gives the
  `eth_signTypedData_v4` document of an EIP-712 payload, and
  `Transaction.signing_message()` the bytes for `personal_sign` of the others.
  Attach the wallet's signature with `with_signature`.
- The EIP-712 payloads carry `signature_chain_id`, the `chainId` of the
  typed-data domain. A wallet sets it to the network it is connected to. It
  affects only the signature: no funds move on that network. The default is
  `DEFAULT_SIGNATURE_CHAIN_ID` (`0`, no network).
- Nonces are per signer. `Transaction.new` takes the current unix time in
  milliseconds, and never repeats a nonce within one process. If two
  processes sign with the same key, pass each its own `nonce`.
- Decimals are `Decimal`, `int` or `str`, never `float`. They are signed as
  written: `Decimal("0.5")` and `Decimal("0.50")` give different signatures.
  Both are valid.
- Addresses may be lowercase, uppercase or EIP-55 mixed case. Mixed case must
  have a valid checksum.

## Stream

```python
from calabi_client.ws import L2BookSubscription, Stream, WsClient

async with await WsClient.connect() as ws:
    await ws.subscribe([L2BookSubscription(market_id=0, nlevels=5)])
    async for message in ws:
        if isinstance(message, Stream):
            print(message.topic, message.data)
```

Each topic sends a snapshot first, then live frames in ledger order. Replace
the topic's state with every snapshot (after a subscribe, a `Resync` or a
reconnect). After a reconnect, subscribe again. Read the connection without
pauses: the server closes one that does not read a frame within 15 seconds.

## Examples

```sh
uv run examples/stream.py
CALABI_PRIVATE_KEY=0x… uv run examples/place_order.py
```

## Tests

```sh
uv run pytest                                # offline
CALABI_LIVE=1 uv run pytest -m live          # read-only checks against mainnet
HYPOTHESIS_PROFILE=thorough uv run pytest    # 50 times more generated cases
```

The offline tests check the signed bytes and digests of every payload against
the chain's golden vectors, and the signed requests and typed data of
[`testdata/`](../testdata/). They decode the server's golden JSON fixtures and
encode them back, and run the REST and WebSocket clients against local
servers.

## Signed bytes

`Transaction.from_signing_bytes` reads a transaction back from its signed
bytes. The repository README gives their byte layout.
