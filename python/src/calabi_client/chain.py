"""The chains a transaction can be signed for, and the mainnet endpoints."""

from enum import IntEnum

#: Base URL of the mainnet REST API.
MAINNET_REST_URL = "https://api.calabi.xyz"

#: URL of the mainnet WebSocket feed.
MAINNET_WS_URL = "wss://api.calabi.xyz/ws"


class ChainId(IntEnum):
    """The chain a transaction is signed for.

    The envelope carries one byte: `1` for mainnet, `0` for every other chain.
    A node refuses any other value.
    """

    TESTNET = 0
    """Testnets and local chains."""

    MAINNET = 1
