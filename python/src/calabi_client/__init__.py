"""Client for the Calabi exchange API.

- `calabi_client.tx`: transaction payloads, the signed envelope and both
  signing schemes (BCS + EIP-191, EIP-712).
- `calabi_client.types`: the JSON types of the REST API.
- `calabi_client.ws`: the WebSocket protocol and `WsClient`.
- `RestClient`: the REST API.

```python
from decimal import Decimal

from eth_account import Account

from calabi_client import ChainId, RestClient, Transaction
from calabi_client.tx import OrderRequest, PlaceOrder

key = Account.from_key("0x...")
order = OrderRequest.limit(0, "buy", Decimal("0.01"), Decimal("40000")).post_only()
signed = Transaction.new(key.address, PlaceOrder.single(order), ChainId.MAINNET).sign(key)

async with RestClient() as client:
    committed = await client.submit(signed)
```
"""

from calabi_client.chain import MAINNET_REST_URL, MAINNET_WS_URL, ChainId
from calabi_client.errors import (
    ApiError,
    CalabiError,
    ErrorCode,
    ErrorDetails,
    ExchangeErrorView,
    HttpStatusError,
    TransactionFailedError,
)
from calabi_client.invite import InviteCodeAction, InviteCodesRequest, InviteRedeemRequest
from calabi_client.rest import CandlesQuery, HistoryQuery, RestClient
from calabi_client.tx import Payload, SignedTransaction, Transaction
from calabi_client.ws import WsClient

__version__ = "0.1.0"

#: The exchange API version (`GET /v1/version`) this package implements.
API_VERSION = 20

__all__ = [
    "API_VERSION",
    "MAINNET_REST_URL",
    "MAINNET_WS_URL",
    "ApiError",
    "CalabiError",
    "CandlesQuery",
    "ChainId",
    "ErrorCode",
    "ErrorDetails",
    "ExchangeErrorView",
    "HistoryQuery",
    "HttpStatusError",
    "InviteCodeAction",
    "InviteCodesRequest",
    "InviteRedeemRequest",
    "Payload",
    "RestClient",
    "SignedTransaction",
    "Transaction",
    "TransactionFailedError",
    "WsClient",
]
