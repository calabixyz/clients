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


def _canonical(value: Decimal) -> Decimal:
    """`value` with trailing fractional zeros removed; zero is `Decimal(0)`."""
    if value.is_zero():
        return Decimal(0)
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)
    if exponent < 0:
        end = len(digits)
        while exponent < 0 and end > 0 and digits[end - 1] == 0:
            end -= 1
            exponent += 1
        return Decimal((sign, digits[:end], exponent))
    return value


def decimal(value: DecimalLike) -> Decimal:
    """A finite `Decimal` in canonical form (no trailing fractional zeros, no
    `-0`). `"0.50"` becomes `0.5`, `"100.00"` becomes `100`, `"0.000"` becomes
    `0`."""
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
    return _canonical(result)


def decimal_text(value: Decimal) -> str:
    """The digits the chain signs: canonical plain notation, never an exponent,
    with no trailing fractional zeros and no `-0`. `Decimal("0.50")` gives
    `"0.5"`, `Decimal("100.00")` gives `"100"`, `Decimal("0.000")` gives `"0"`,
    `Decimal("1E+3")` gives `"1000"`, `Decimal("1E-7")` gives `"0.0000001"`."""
    return format(decimal(value), "f")
