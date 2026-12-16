# Changelog

## [0.1.1] — 2026-12-16

### Removed

- Old endpoints.

## [0.1.0] — 2026-12-10

First release, tested against exchange API version 21.

### Added

- Every user transaction payload (BCS indexes 0 to 20), the signed envelope,
  and both signing schemes (BCS + EIP-191, EIP-712).
- `RestClient` for every public route of the exchange API.
- `WsClient` and the typed WebSocket protocol: subscriptions, topics, server
  messages and account frames.
- Signed invite-code requests and invite redemption.
- `Transaction::from_signing_bytes`: reads a transaction back from its
  signed bytes.
- Test vectors in `testdata/vectors/` for other implementations: signed
  requests, EIP-712 typed data and BCS field encodings.
