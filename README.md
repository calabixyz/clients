# Calabi clients

Client libraries for the [Calabi](https://calabi.xyz) exchange API: the
payloads a user signs, both signing schemes, the REST API and the WebSocket
feed.

| Folder | Language | Package |
|--------|----------|---------|
| [`rust/`](rust/) | Rust | `calabi-client` on crates.io |
| [`python/`](python/) | Python | `calabi-client` on PyPI |
| [`testdata/`](testdata/) | any | The test data every client runs against |

## Test data

Both clients run the same files, and any other implementation can use them.

- `testdata/vectors/transactions.json`: complete signed requests, signed by a
  public test key (account 0 of Anvil and Hardhat; never fund it). Each has
  the request body, the signed bytes and the digest. An EIP-712 vector also
  has the `eth_signTypedData_v4` document and its type hash, domain separator
  and struct hash. ECDSA signatures are deterministic (RFC 6979), so a correct
  implementation reproduces each signature exactly.
- `testdata/vectors/encoding.json`: the BCS bytes of single fields and
  structs.
- `testdata/vectors/chain_goldens.json`: one sample of every payload in one
  fixed envelope, with its signed bytes and digest.
- `testdata/fixtures/`: the server's JSON for the public REST responses and
  WebSocket messages.

The vectors come from the chain's own implementation.

## Signed bytes

The signed bytes are a 37-byte header, then the payload:

| Offset | Bytes | Field |
|--------|-------|-------|
| 0  | 20 | account |
| 20 | 8  | nonce, u64 little endian |
| 28 | 8  | expiresAt, u64 little endian |
| 36 | 1  | chain id: `1` mainnet, `0` other chains |
| 37 | 1  | payload version, `0` |
| 38 | …  | payload: variant index (ULEB128), then its fields in order |

## License

Apache-2.0. See [`LICENSE`](LICENSE).
