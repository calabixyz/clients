"""Checks for the two values a caller most often gets wrong: addresses and
decimals."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from eth_utils.address import is_checksum_address

#: A decimal as a `Decimal`, an `int` or a string such as `"0.5"`. Never a
#: `float`: it cannot hold most decimal values exactly.
DecimalLike = Decimal | int | str

_HEX_ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")


def address(value: str) -> str:
    """An address as `0x` and 40 lowercase hex digits.

    Accepts lowercase, uppercase or EIP-55 mixed case. Mixed case must be a
    valid EIP-55 checksum, as the server requires.
    """
    if not isinstance(value, str):
        raise TypeError(f"an address must be a str, got {type(value).__name__}")
    if not _HEX_ADDRESS.fullmatch(value):
        raise ValueError(f"not an address: {value!r}")
    digits = value[2:]
    mixed = digits != digits.lower() and digits != digits.upper()
    if mixed and not is_checksum_address(value):
        raise ValueError(f"address has an invalid EIP-55 checksum: {value}")
    return "0x" + digits.lower()


def address_bytes(value: str) -> bytes:
    return bytes.fromhex(address(value)[2:])


def decimal(value: DecimalLike) -> Decimal:
    """A finite `Decimal`. Keeps the scale it is written with: `"0.50"` stays
    `0.50`."""
    if isinstance(value, bool | float):
        raise TypeError(f"a decimal cannot be a {type(value).__name__}: use Decimal or str")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int | str):
        try:
            result = Decimal(value)
        except InvalidOperation:
            raise ValueError(f"not a decimal: {value!r}") from None
    else:
        raise TypeError(f"a decimal must be a Decimal, int or str, got {type(value).__name__}")
    if not result.is_finite():
        raise ValueError(f"a decimal must be finite, got {result}")
    if result.is_zero() and result.is_signed():
        raise ValueError("a decimal cannot be negative zero")
    return result


def decimal_text(value: Decimal) -> str:
    """The digits the chain signs: plain notation, never an exponent, with the
    scale of `value`. `Decimal("0.50")` gives `"0.50"`, `Decimal("1E+3")`
    gives `"1000"`."""
    return format(value, "f")
