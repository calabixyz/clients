"""The payloads a user signs.

BCS encodes struct fields in order and enum variants by index, so the
`serialize` methods here write the chain's field order, and `INDEX` is each
payload's variant index. Both are part of the signed bytes and must not
change.

Every class is a frozen, keyword-only dataclass. Decimals accept `Decimal`,
`int` or `str`, never `float`. Addresses accept any valid spelling and are
kept as lowercase hex.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from typing import Any, ClassVar, Self, TypeVar

from calabi_bcs import Deserializer, InvalidVariantError, Serializer

from calabi_client.types.common import USDC, MarginMode, OrderSide, TimeInForce
from calabi_client.values import address, address_bytes, decimal, decimal_text

#: Default `signature_chain_id` of the EIP-712 payloads. `0` names no network.
#:
#: `signature_chain_id` is the `chainId` of the EIP-712 domain. A wallet sets it
#: to the network it is connected to. The exchange only uses it to check the
#: signature: it selects no network and moves no funds on one. A key that signs
#: without a wallet can keep this value.
DEFAULT_SIGNATURE_CHAIN_ID = 0

_U64_MAX = 2**64 - 1

E = TypeVar("E", bound=StrEnum)

# BCS writes the position of an enum member. These tuples fix the order.
_SIDES = (OrderSide.BUY, OrderSide.SELL)
_TIMES_IN_FORCE = (
    TimeInForce.GOOD_TIL_CANCELLED,
    TimeInForce.IMMEDIATE_OR_CANCEL,
    TimeInForce.POST_ONLY,
)
_MARGIN_MODES = (MarginMode.CROSS, MarginMode.ISOLATED)


class SigningScheme(StrEnum):
    EIP191 = "eip191"
    """`personal_sign` of `keccak256("Calabi::SigningTransaction") ‖ BCS`."""
    EIP712 = "eip712"
    """Typed data a wallet can display."""


# ─── Field checks and encodings ──────────────────────────────────────────────


def _set(obj: object, name: str, value: object) -> None:
    object.__setattr__(obj, name, value)


def _u64(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, got {type(value).__name__}")
    if not 0 <= value <= _U64_MAX:
        raise ValueError(f"{name} {value} does not fit a u64")
    return value


def _flag(value: bool, name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a bool, got {type(value).__name__}")
    return value


def _member(value: E | str, enum: type[E], name: str) -> E:
    if isinstance(value, enum):
        return value
    if isinstance(value, str):
        return enum(value)
    raise TypeError(f"{name} must be a {enum.__name__}, got {type(value).__name__}")


def _write_decimal(serializer: Serializer, value: Decimal) -> None:
    serializer.str(decimal_text(value))


def _read_decimal(deserializer: Deserializer) -> Decimal:
    text = deserializer.str()
    value = decimal(text)
    if decimal_text(value) != text:
        raise ValueError(f"decimal is not in plain notation: {text!r}")
    return value


def _write_address(serializer: Serializer, value: str) -> None:
    serializer.fixed_bytes(address_bytes(value), 20)


def _read_address(deserializer: Deserializer) -> str:
    return "0x" + deserializer.fixed_bytes(20).hex()


def _write_index(serializer: Serializer, member: object, members: tuple[object, ...]) -> None:
    serializer.variant_index(members.index(member))


def _read_index(deserializer: Deserializer, members: tuple[E, ...]) -> E:
    index = deserializer.variant_index()
    if index >= len(members):
        raise InvalidVariantError(f"no variant {index} in {type(members[0]).__name__}")
    return members[index]


def _fields(data: object, *names: str, optional: tuple[str, ...] = ()) -> dict[str, Any]:
    """`data` as a JSON object with exactly these keys. Keys in `optional` may
    be absent."""
    if not isinstance(data, Mapping):
        raise TypeError(f"expected a JSON object, got {type(data).__name__}")
    missing = [n for n in names if n not in data and n not in optional]
    unknown = [k for k in data if k not in names]
    if missing or unknown:
        raise ValueError(f"JSON keys: missing {missing}, unknown {unknown}")
    return dict(data)


def _tagged(data: object) -> tuple[str, Any]:
    """The single key and value of an externally tagged JSON object."""
    if not isinstance(data, Mapping) or len(data) != 1:
        raise ValueError(f"expected an object with one key, got {data!r}")
    return next(iter(data.items()))


# ─── Order types ─────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """A market order: fills at once within `max_slippage` (a fraction, `0.01`
    is 1%) of the mark price."""

    max_slippage: Decimal
    TAG: ClassVar[str] = "market"

    def __post_init__(self) -> None:
        _set(self, "max_slippage", decimal(self.max_slippage))

    def serialize(self, serializer: Serializer) -> None:
        serializer.variant_index(0)
        _write_decimal(serializer, self.max_slippage)

    def to_json(self) -> dict[str, Any]:
        return {"market": {"maxSlippage": decimal_text(self.max_slippage)}}


@dataclass(frozen=True, slots=True, kw_only=True)
class Limit:
    """A limit order at `price`."""

    price: Decimal
    TAG: ClassVar[str] = "limit"

    def __post_init__(self) -> None:
        _set(self, "price", decimal(self.price))

    def serialize(self, serializer: Serializer) -> None:
        serializer.variant_index(1)
        _write_decimal(serializer, self.price)

    def to_json(self) -> dict[str, Any]:
        return {"limit": {"price": decimal_text(self.price)}}


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketExecution:
    """A fired trigger becomes a market order within `max_slippage` of the mark."""

    max_slippage: Decimal

    def __post_init__(self) -> None:
        _set(self, "max_slippage", decimal(self.max_slippage))

    def serialize(self, serializer: Serializer) -> None:
        serializer.variant_index(0)
        _write_decimal(serializer, self.max_slippage)

    def to_json(self) -> dict[str, Any]:
        return {"market": {"maxSlippage": decimal_text(self.max_slippage)}}


@dataclass(frozen=True, slots=True, kw_only=True)
class LimitExecution:
    """A fired trigger becomes a limit order at `price`."""

    price: Decimal

    def __post_init__(self) -> None:
        _set(self, "price", decimal(self.price))

    def serialize(self, serializer: Serializer) -> None:
        serializer.variant_index(1)
        _write_decimal(serializer, self.price)

    def to_json(self) -> dict[str, Any]:
        return {"limit": {"price": decimal_text(self.price)}}


TriggerExecution = MarketExecution | LimitExecution


def read_trigger_execution(deserializer: Deserializer) -> TriggerExecution:
    index = deserializer.variant_index()
    if index == 0:
        return MarketExecution(max_slippage=_read_decimal(deserializer))
    if index == 1:
        return LimitExecution(price=_read_decimal(deserializer))
    raise InvalidVariantError(f"no TriggerExecution variant {index}")


def trigger_execution_from_json(data: object) -> TriggerExecution:
    tag, body = _tagged(data)
    if tag == "market":
        return MarketExecution(max_slippage=_fields(body, "maxSlippage")["maxSlippage"])
    if tag == "limit":
        return LimitExecution(price=_fields(body, "price")["price"])
    raise ValueError(f"unknown trigger execution {tag!r}")


@dataclass(frozen=True, slots=True, kw_only=True)
class Trigger:
    """A stop-loss or take-profit: the mark price that fires it, and the order
    it becomes."""

    trigger_price: Decimal
    execution: TriggerExecution

    def __post_init__(self) -> None:
        _set(self, "trigger_price", decimal(self.trigger_price))
        if not isinstance(self.execution, MarketExecution | LimitExecution):
            raise TypeError("execution must be a MarketExecution or a LimitExecution")

    @classmethod
    def market(cls, trigger_price: Decimal | str, max_slippage: Decimal | str) -> Trigger:
        """Fires as a market order within `max_slippage` of the mark."""
        return cls(
            trigger_price=decimal(trigger_price),
            execution=MarketExecution(max_slippage=decimal(max_slippage)),
        )

    @classmethod
    def limit(cls, trigger_price: Decimal | str, price: Decimal | str) -> Trigger:
        """Fires as a limit order at `price`."""
        return cls(
            trigger_price=decimal(trigger_price), execution=LimitExecution(price=decimal(price))
        )

    def time_in_force(self) -> TimeInForce:
        """`ioc` for a market execution, which never rests; `gtc` for a limit."""
        if isinstance(self.execution, MarketExecution):
            return TimeInForce.IMMEDIATE_OR_CANCEL
        return TimeInForce.GOOD_TIL_CANCELLED

    def serialize(self, serializer: Serializer) -> None:
        _write_decimal(serializer, self.trigger_price)
        serializer.struct(self.execution)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            trigger_price=_read_decimal(deserializer),
            execution=read_trigger_execution(deserializer),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "triggerPrice": decimal_text(self.trigger_price),
            "execution": self.execution.to_json(),
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "triggerPrice", "execution")
        return cls(
            trigger_price=fields["triggerPrice"],
            execution=trigger_execution_from_json(fields["execution"]),
        )


def _trigger_from_json(data: object) -> Trigger | None:
    return None if data is None else Trigger.from_json(data)


@dataclass(frozen=True, slots=True, kw_only=True)
class StopLoss:
    """Waits off the book until the mark moves against the position: a buy
    fires at or above the trigger price, a sell at or below it."""

    trigger: Trigger
    TAG: ClassVar[str] = "stopLoss"

    def serialize(self, serializer: Serializer) -> None:
        serializer.variant_index(2)
        self.trigger.serialize(serializer)

    def to_json(self) -> dict[str, Any]:
        return {"stopLoss": self.trigger.to_json()}


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeProfit:
    """Waits off the book until the mark moves in favour of the position: a
    buy fires at or below the trigger price, a sell at or above it."""

    trigger: Trigger
    TAG: ClassVar[str] = "takeProfit"

    def serialize(self, serializer: Serializer) -> None:
        serializer.variant_index(3)
        self.trigger.serialize(serializer)

    def to_json(self) -> dict[str, Any]:
        return {"takeProfit": self.trigger.to_json()}


OrderType = Market | Limit | StopLoss | TakeProfit


def read_order_type(deserializer: Deserializer) -> OrderType:
    index = deserializer.variant_index()
    if index == 0:
        return Market(max_slippage=_read_decimal(deserializer))
    if index == 1:
        return Limit(price=_read_decimal(deserializer))
    if index == 2:
        return StopLoss(trigger=Trigger.deserialize(deserializer))
    if index == 3:
        return TakeProfit(trigger=Trigger.deserialize(deserializer))
    raise InvalidVariantError(f"no OrderType variant {index}")


def order_type_from_json(data: object) -> OrderType:
    tag, body = _tagged(data)
    if tag == "market":
        return Market(max_slippage=_fields(body, "maxSlippage")["maxSlippage"])
    if tag == "limit":
        return Limit(price=_fields(body, "price")["price"])
    if tag == "stopLoss":
        return StopLoss(trigger=Trigger.from_json(body))
    if tag == "takeProfit":
        return TakeProfit(trigger=Trigger.from_json(body))
    raise ValueError(f"unknown order type {tag!r}")


# ─── Orders ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderRequest:
    market_id: int
    side: OrderSide
    size: Decimal
    """Base units: a multiple of the lot size, at least the minimum size."""
    order_type: OrderType
    time_in_force: TimeInForce
    """Must be `ioc` for a market order, and for a trigger order with a market
    execution."""
    reduce_only: bool = False
    client_order_id: int | None = None
    """At most `2**53 - 1`, unique among the account's open orders."""

    def __post_init__(self) -> None:
        _u64(self.market_id, "market_id")
        _set(self, "side", _member(self.side, OrderSide, "side"))
        _set(self, "size", decimal(self.size))
        if not isinstance(self.order_type, Market | Limit | StopLoss | TakeProfit):
            raise TypeError("order_type must be Market, Limit, StopLoss or TakeProfit")
        _set(self, "time_in_force", _member(self.time_in_force, TimeInForce, "time_in_force"))
        _flag(self.reduce_only, "reduce_only")
        if self.client_order_id is not None:
            _u64(self.client_order_id, "client_order_id")

    @classmethod
    def limit(
        cls, market_id: int, side: OrderSide | str, size: Decimal | str, price: Decimal | str
    ) -> OrderRequest:
        """A good-til-cancelled limit order."""
        return cls(
            market_id=market_id,
            side=OrderSide(side),
            size=decimal(size),
            order_type=Limit(price=decimal(price)),
            time_in_force=TimeInForce.GOOD_TIL_CANCELLED,
        )

    @classmethod
    def market(
        cls,
        market_id: int,
        side: OrderSide | str,
        size: Decimal | str,
        max_slippage: Decimal | str,
    ) -> OrderRequest:
        """A market order: fills at once within `max_slippage` of the mark."""
        return cls(
            market_id=market_id,
            side=OrderSide(side),
            size=decimal(size),
            order_type=Market(max_slippage=decimal(max_slippage)),
            time_in_force=TimeInForce.IMMEDIATE_OR_CANCEL,
        )

    @classmethod
    def stop_loss(
        cls, market_id: int, side: OrderSide | str, size: Decimal | str, trigger: Trigger
    ) -> OrderRequest:
        return cls(
            market_id=market_id,
            side=OrderSide(side),
            size=decimal(size),
            order_type=StopLoss(trigger=trigger),
            time_in_force=trigger.time_in_force(),
        )

    @classmethod
    def take_profit(
        cls, market_id: int, side: OrderSide | str, size: Decimal | str, trigger: Trigger
    ) -> OrderRequest:
        return cls(
            market_id=market_id,
            side=OrderSide(side),
            size=decimal(size),
            order_type=TakeProfit(trigger=trigger),
            time_in_force=trigger.time_in_force(),
        )

    def with_time_in_force(self, time_in_force: TimeInForce | str) -> OrderRequest:
        return replace(self, time_in_force=TimeInForce(time_in_force))

    def post_only(self) -> OrderRequest:
        return self.with_time_in_force(TimeInForce.POST_ONLY)

    def ioc(self) -> OrderRequest:
        return self.with_time_in_force(TimeInForce.IMMEDIATE_OR_CANCEL)

    def as_reduce_only(self) -> OrderRequest:
        return replace(self, reduce_only=True)

    def with_client_order_id(self, client_order_id: int) -> OrderRequest:
        return replace(self, client_order_id=client_order_id)

    def serialize(self, serializer: Serializer) -> None:
        serializer.u64(self.market_id)
        _write_index(serializer, self.side, _SIDES)
        _write_decimal(serializer, self.size)
        serializer.struct(self.order_type)
        _write_index(serializer, self.time_in_force, _TIMES_IN_FORCE)
        serializer.bool(self.reduce_only)
        serializer.option(self.client_order_id, Serializer.u64)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            market_id=deserializer.u64(),
            side=_read_index(deserializer, _SIDES),
            size=_read_decimal(deserializer),
            order_type=read_order_type(deserializer),
            time_in_force=_read_index(deserializer, _TIMES_IN_FORCE),
            reduce_only=deserializer.bool(),
            client_order_id=deserializer.option(Deserializer.u64),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "marketId": self.market_id,
            "side": self.side.value,
            "size": decimal_text(self.size),
            "orderType": self.order_type.to_json(),
            "timeInForce": self.time_in_force.value,
            "reduceOnly": self.reduce_only,
            "clientOrderId": self.client_order_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(
            data,
            "marketId",
            "side",
            "size",
            "orderType",
            "timeInForce",
            "reduceOnly",
            "clientOrderId",
        )
        return cls(
            market_id=fields["marketId"],
            side=fields["side"],
            size=fields["size"],
            order_type=order_type_from_json(fields["orderType"]),
            time_in_force=fields["timeInForce"],
            reduce_only=fields["reduceOnly"],
            client_order_id=fields["clientOrderId"],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaceOrder:
    """Places 1 to 50 orders, in list order. The transaction is atomic: a hard
    failure of one order fails all of them."""

    orders: tuple[OrderRequest, ...]
    INDEX: ClassVar[int] = 0
    KIND: ClassVar[str] = "placeOrder"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        orders = tuple(self.orders)
        if not all(isinstance(order, OrderRequest) for order in orders):
            raise TypeError("orders must be OrderRequest values")
        _set(self, "orders", orders)

    @classmethod
    def single(cls, order: OrderRequest) -> PlaceOrder:
        return cls(orders=(order,))

    def serialize(self, serializer: Serializer) -> None:
        serializer.sequence(self.orders, Serializer.struct)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(orders=tuple(deserializer.sequence(lambda d: d.struct(OrderRequest))))

    def to_json(self) -> dict[str, Any]:
        return {"orders": [order.to_json() for order in self.orders]}

    @classmethod
    def from_json(cls, data: object) -> Self:
        orders = _fields(data, "orders")["orders"]
        return cls(orders=tuple(OrderRequest.from_json(order) for order in orders))


@dataclass(frozen=True, slots=True, kw_only=True)
class ModifyOrderSize:
    """Sets the remaining size of a resting order. A larger size moves the
    order to the back of its price level."""

    order_id: int
    size: Decimal
    INDEX: ClassVar[int] = 1
    KIND: ClassVar[str] = "modifyOrderSize"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _u64(self.order_id, "order_id")
        _set(self, "size", decimal(self.size))

    def serialize(self, serializer: Serializer) -> None:
        serializer.u64(self.order_id)
        _write_decimal(serializer, self.size)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(order_id=deserializer.u64(), size=_read_decimal(deserializer))

    def to_json(self) -> dict[str, Any]:
        return {"orderId": self.order_id, "size": decimal_text(self.size)}

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "orderId", "size")
        return cls(order_id=fields["orderId"], size=fields["size"])


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelOrders:
    """Cancels 1 to 50 orders by id, or every open order of the account."""

    order_ids: tuple[int, ...]
    """Empty with `cancel_all`."""
    cancel_all: bool
    market_id: int | None
    """With `cancel_all`, limits it to one market. Must be `None` otherwise."""
    INDEX: ClassVar[int] = 2
    KIND: ClassVar[str] = "cancelOrders"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        ids = tuple(self.order_ids)
        for order_id in ids:
            _u64(order_id, "order_ids")
        _set(self, "order_ids", ids)
        _flag(self.cancel_all, "cancel_all")
        if self.market_id is not None:
            _u64(self.market_id, "market_id")

    @classmethod
    def ids(cls, order_ids: Sequence[int]) -> CancelOrders:
        return cls(order_ids=tuple(order_ids), cancel_all=False, market_id=None)

    @classmethod
    def all(cls, market_id: int | None = None) -> CancelOrders:
        """Every open order, trigger orders included. `market_id` limits it to
        one market."""
        return cls(order_ids=(), cancel_all=True, market_id=market_id)

    def serialize(self, serializer: Serializer) -> None:
        serializer.sequence(self.order_ids, Serializer.u64)
        serializer.bool(self.cancel_all)
        serializer.option(self.market_id, Serializer.u64)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            order_ids=tuple(deserializer.sequence(Deserializer.u64)),
            cancel_all=deserializer.bool(),
            market_id=deserializer.option(Deserializer.u64),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "orderIds": list(self.order_ids),
            "cancelAll": self.cancel_all,
            "marketId": self.market_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        # The server lets `cancelAll` be omitted; it is then false.
        fields = _fields(data, "orderIds", "cancelAll", "marketId", optional=("cancelAll",))
        return cls(
            order_ids=tuple(fields["orderIds"]),
            cancel_all=fields.get("cancelAll", False),
            market_id=fields["marketId"],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelByCloid:
    """Cancels the account's open orders that hold these client order ids."""

    client_order_ids: tuple[int, ...]
    INDEX: ClassVar[int] = 3
    KIND: ClassVar[str] = "cancelByCloid"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        ids = tuple(self.client_order_ids)
        for client_order_id in ids:
            _u64(client_order_id, "client_order_ids")
        _set(self, "client_order_ids", ids)

    def serialize(self, serializer: Serializer) -> None:
        serializer.sequence(self.client_order_ids, Serializer.u64)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(client_order_ids=tuple(deserializer.sequence(Deserializer.u64)))

    def to_json(self) -> dict[str, Any]:
        return {"clientOrderIds": list(self.client_order_ids)}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(client_order_ids=tuple(_fields(data, "clientOrderIds")["clientOrderIds"]))


def _optional_trigger(value: Trigger | None, name: str) -> None:
    if value is not None and not isinstance(value, Trigger):
        raise TypeError(f"{name} must be a Trigger or None")


@dataclass(frozen=True, slots=True, kw_only=True)
class SetPositionTpSl:
    """The legs the position on one market should have. A `None` leg is
    cancelled if it exists; sending the same legs again changes nothing."""

    market_id: int
    take_profit: Trigger | None
    stop_loss: Trigger | None
    INDEX: ClassVar[int] = 4
    KIND: ClassVar[str] = "setPositionTpSl"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _u64(self.market_id, "market_id")
        _optional_trigger(self.take_profit, "take_profit")
        _optional_trigger(self.stop_loss, "stop_loss")

    def serialize(self, serializer: Serializer) -> None:
        serializer.u64(self.market_id)
        serializer.option(self.take_profit, Serializer.struct)
        serializer.option(self.stop_loss, Serializer.struct)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            market_id=deserializer.u64(),
            take_profit=deserializer.option(lambda d: d.struct(Trigger)),
            stop_loss=deserializer.option(lambda d: d.struct(Trigger)),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "marketId": self.market_id,
            "takeProfit": None if self.take_profit is None else self.take_profit.to_json(),
            "stopLoss": None if self.stop_loss is None else self.stop_loss.to_json(),
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "marketId", "takeProfit", "stopLoss")
        return cls(
            market_id=fields["marketId"],
            take_profit=_trigger_from_json(fields["takeProfit"]),
            stop_loss=_trigger_from_json(fields["stopLoss"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaceBracketOrder:
    """An entry order with a take-profit and/or a stop-loss that arm on its
    first fill."""

    order: OrderRequest
    """A market or limit order that is not reduce-only."""
    take_profit: Trigger | None
    stop_loss: Trigger | None
    INDEX: ClassVar[int] = 5
    KIND: ClassVar[str] = "placeBracketOrder"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        if not isinstance(self.order, OrderRequest):
            raise TypeError("order must be an OrderRequest")
        _optional_trigger(self.take_profit, "take_profit")
        _optional_trigger(self.stop_loss, "stop_loss")

    def serialize(self, serializer: Serializer) -> None:
        serializer.struct(self.order)
        serializer.option(self.take_profit, Serializer.struct)
        serializer.option(self.stop_loss, Serializer.struct)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            order=deserializer.struct(OrderRequest),
            take_profit=deserializer.option(lambda d: d.struct(Trigger)),
            stop_loss=deserializer.option(lambda d: d.struct(Trigger)),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "order": self.order.to_json(),
            "takeProfit": None if self.take_profit is None else self.take_profit.to_json(),
            "stopLoss": None if self.stop_loss is None else self.stop_loss.to_json(),
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "order", "takeProfit", "stopLoss")
        return cls(
            order=OrderRequest.from_json(fields["order"]),
            take_profit=_trigger_from_json(fields["takeProfit"]),
            stop_loss=_trigger_from_json(fields["stopLoss"]),
        )


# ─── Margin and account settings ─────────────────────────────────────────────
#
# The payloads that carry an `account` must name the envelope account.


@dataclass(frozen=True, slots=True, kw_only=True)
class AdjustIsolatedMargin:
    """Adds collateral to an isolated position (positive `amount`) or removes
    it (negative)."""

    account: str
    market_id: int
    amount: Decimal
    INDEX: ClassVar[int] = 6
    KIND: ClassVar[str] = "adjustIsolatedMargin"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))
        _u64(self.market_id, "market_id")
        _set(self, "amount", decimal(self.amount))

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)
        serializer.u64(self.market_id)
        _write_decimal(serializer, self.amount)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            account=_read_address(deserializer),
            market_id=deserializer.u64(),
            amount=_read_decimal(deserializer),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "marketId": self.market_id,
            "amount": decimal_text(self.amount),
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "account", "marketId", "amount")
        return cls(account=fields["account"], market_id=fields["marketId"], amount=fields["amount"])


@dataclass(frozen=True, slots=True, kw_only=True)
class SetLeverage:
    """Refused while the account has open orders on the market."""

    account: str
    market_id: int
    leverage: Decimal
    INDEX: ClassVar[int] = 7
    KIND: ClassVar[str] = "setLeverage"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))
        _u64(self.market_id, "market_id")
        _set(self, "leverage", decimal(self.leverage))

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)
        serializer.u64(self.market_id)
        _write_decimal(serializer, self.leverage)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            account=_read_address(deserializer),
            market_id=deserializer.u64(),
            leverage=_read_decimal(deserializer),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "marketId": self.market_id,
            "leverage": decimal_text(self.leverage),
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "account", "marketId", "leverage")
        return cls(
            account=fields["account"], market_id=fields["marketId"], leverage=fields["leverage"]
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SetMarginMode:
    """Refused while the account has a position or a resting order on the
    market."""

    account: str
    market_id: int
    margin_mode: MarginMode
    INDEX: ClassVar[int] = 8
    KIND: ClassVar[str] = "setMarginMode"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))
        _u64(self.market_id, "market_id")
        _set(self, "margin_mode", _member(self.margin_mode, MarginMode, "margin_mode"))

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)
        serializer.u64(self.market_id)
        _write_index(serializer, self.margin_mode, _MARGIN_MODES)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            account=_read_address(deserializer),
            market_id=deserializer.u64(),
            margin_mode=_read_index(deserializer, _MARGIN_MODES),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "marketId": self.market_id,
            "marginMode": self.margin_mode.value,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "account", "marketId", "marginMode")
        return cls(
            account=fields["account"],
            market_id=fields["marketId"],
            margin_mode=fields["marginMode"],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateSubaccount:
    """Creates the owner's next subaccount (1 to 7). `account` is the master
    address."""

    account: str
    INDEX: ClassVar[int] = 9
    KIND: ClassVar[str] = "createSubaccount"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(account=_read_address(deserializer))

    def to_json(self) -> dict[str, Any]:
        return {"account": self.account}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(account=_fields(data, "account")["account"])


# ─── Funds (EIP-712) ─────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class Transfer:
    """Moves USDC between two exchange accounts of the same owner, such as the
    master account and a subaccount. `from_` must be the envelope account."""

    from_: str
    to: str
    amount: Decimal
    asset_id: int = USDC
    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 10
    KIND: ClassVar[str] = "transfer"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _set(self, "from_", address(self.from_))
        _set(self, "to", address(self.to))
        _set(self, "amount", decimal(self.amount))
        _u64(self.asset_id, "asset_id")
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.from_)
        _write_address(serializer, self.to)
        serializer.u64(self.asset_id)
        _write_decimal(serializer, self.amount)
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            from_=_read_address(deserializer),
            to=_read_address(deserializer),
            asset_id=deserializer.u64(),
            amount=_read_decimal(deserializer),
            signature_chain_id=deserializer.u64(),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "from": self.from_,
            "to": self.to,
            "assetId": self.asset_id,
            "amount": decimal_text(self.amount),
            "signatureChainId": self.signature_chain_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "from", "to", "assetId", "amount", "signatureChainId")
        return cls(
            from_=fields["from"],
            to=fields["to"],
            asset_id=fields["assetId"],
            amount=fields["amount"],
            signature_chain_id=fields["signatureChainId"],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestWithdrawal:
    """Withdraws USDC from the envelope account. The bridge pays it out to the
    same address on Arbitrum."""

    amount: Decimal
    """The total debit, bridge fee included. At most 6 decimal places."""
    asset_id: int = USDC
    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 11
    KIND: ClassVar[str] = "requestWithdrawal"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _set(self, "amount", decimal(self.amount))
        _u64(self.asset_id, "asset_id")
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        serializer.u64(self.asset_id)
        _write_decimal(serializer, self.amount)
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            asset_id=deserializer.u64(),
            amount=_read_decimal(deserializer),
            signature_chain_id=deserializer.u64(),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "assetId": self.asset_id,
            "amount": decimal_text(self.amount),
            "signatureChainId": self.signature_chain_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "assetId", "amount", "signatureChainId")
        return cls(
            asset_id=fields["assetId"],
            amount=fields["amount"],
            signature_chain_id=fields["signatureChainId"],
        )


# ─── Trading keys (EIP-712, signed by the owner itself) ──────────────────────
#
# `account` is the owner's master address, and the envelope account must be
# the signer. A trading key cannot manage keys.


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisterTradingKey:
    """Lets `trading_key` sign for every account of the owner."""

    account: str
    trading_key: str
    name: str
    """A display label, at most 32 bytes."""
    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 12
    KIND: ClassVar[str] = "registerTradingKey"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))
        _set(self, "trading_key", address(self.trading_key))
        if not isinstance(self.name, str):
            raise TypeError("name must be a str")
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)
        _write_address(serializer, self.trading_key)
        serializer.str(self.name)
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            account=_read_address(deserializer),
            trading_key=_read_address(deserializer),
            name=deserializer.str(),
            signature_chain_id=deserializer.u64(),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "tradingKey": self.trading_key,
            "name": self.name,
            "signatureChainId": self.signature_chain_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "account", "tradingKey", "name", "signatureChainId")
        return cls(
            account=fields["account"],
            trading_key=fields["tradingKey"],
            name=fields["name"],
            signature_chain_id=fields["signatureChainId"],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RevokeTradingKey:
    account: str
    trading_key: str
    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 13
    KIND: ClassVar[str] = "revokeTradingKey"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))
        _set(self, "trading_key", address(self.trading_key))
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)
        _write_address(serializer, self.trading_key)
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            account=_read_address(deserializer),
            trading_key=_read_address(deserializer),
            signature_chain_id=deserializer.u64(),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "tradingKey": self.trading_key,
            "signatureChainId": self.signature_chain_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "account", "tradingKey", "signatureChainId")
        return cls(
            account=fields["account"],
            trading_key=fields["tradingKey"],
            signature_chain_id=fields["signatureChainId"],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RenameTradingKey:
    account: str
    trading_key: str
    name: str
    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 14
    KIND: ClassVar[str] = "renameTradingKey"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _set(self, "account", address(self.account))
        _set(self, "trading_key", address(self.trading_key))
        if not isinstance(self.name, str):
            raise TypeError("name must be a str")
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.account)
        _write_address(serializer, self.trading_key)
        serializer.str(self.name)
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(
            account=_read_address(deserializer),
            trading_key=_read_address(deserializer),
            name=deserializer.str(),
            signature_chain_id=deserializer.u64(),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "tradingKey": self.trading_key,
            "name": self.name,
            "signatureChainId": self.signature_chain_id,
        }

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "account", "tradingKey", "name", "signatureChainId")
        return cls(
            account=fields["account"],
            trading_key=fields["tradingKey"],
            name=fields["name"],
            signature_chain_id=fields["signatureChainId"],
        )


# ─── Referral ────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class BindReferrer:
    """Binds the signing wallet to a referrer, for life. EIP-712, signed by the
    wallet itself. Refused once invite mode is on (`bindReferrerClosed`): a
    wallet then gets its referrer from the code it joins with."""

    referrer: str
    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 15
    KIND: ClassVar[str] = "bindReferrer"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _set(self, "referrer", address(self.referrer))
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        _write_address(serializer, self.referrer)
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(referrer=_read_address(deserializer), signature_chain_id=deserializer.u64())

    def to_json(self) -> dict[str, Any]:
        return {"referrer": self.referrer, "signatureChainId": self.signature_chain_id}

    @classmethod
    def from_json(cls, data: object) -> Self:
        fields = _fields(data, "referrer", "signatureChainId")
        return cls(referrer=fields["referrer"], signature_chain_id=fields["signatureChainId"])


# ─── Protocol vault ──────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True, kw_only=True)
class VaultDeposit:
    """Deposits USDC from the signer's master account into the vault."""

    amount: Decimal
    INDEX: ClassVar[int] = 16
    KIND: ClassVar[str] = "vaultDeposit"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _set(self, "amount", decimal(self.amount))

    def serialize(self, serializer: Serializer) -> None:
        _write_decimal(serializer, self.amount)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(amount=_read_decimal(deserializer))

    def to_json(self) -> dict[str, Any]:
        return {"amount": decimal_text(self.amount)}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(amount=_fields(data, "amount")["amount"])


@dataclass(frozen=True, slots=True, kw_only=True)
class VaultRequestWithdraw:
    """Locks the shares `amount` USDC is worth; they pay out after the vault's
    withdrawal delay.

    `None` withdraws the whole balance. BCS writes one decimal string, `"0"`
    for `None`.
    """

    amount: Decimal | None
    """At most 6 decimal places."""
    INDEX: ClassVar[int] = 17
    KIND: ClassVar[str] = "vaultRequestWithdraw"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        if self.amount is not None:
            amount = decimal(self.amount)
            if amount.is_zero():
                raise ValueError("amount 0 is written as null: use None for the whole balance")
            _set(self, "amount", amount)

    def serialize(self, serializer: Serializer) -> None:
        serializer.str("0" if self.amount is None else decimal_text(self.amount))

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        amount = _read_decimal(deserializer)
        if not amount.is_zero():
            return cls(amount=amount)
        if decimal_text(amount) != "0":
            raise ValueError('the whole balance is written as "0"')
        return cls(amount=None)

    def to_json(self) -> dict[str, Any]:
        return {"amount": None if self.amount is None else decimal_text(self.amount)}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(amount=_fields(data, "amount")["amount"])


@dataclass(frozen=True, slots=True, kw_only=True)
class VaultCompleteWithdraw:
    """Pays out a matured withdrawal to its owner. Anyone may send it."""

    withdrawal_id: int
    INDEX: ClassVar[int] = 18
    KIND: ClassVar[str] = "vaultCompleteWithdraw"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        _u64(self.withdrawal_id, "withdrawal_id")

    def serialize(self, serializer: Serializer) -> None:
        serializer.u64(self.withdrawal_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(withdrawal_id=deserializer.u64())

    def to_json(self) -> dict[str, Any]:
        return {"withdrawalId": self.withdrawal_id}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(withdrawal_id=_fields(data, "withdrawalId")["withdrawalId"])


@dataclass(frozen=True, slots=True, kw_only=True)
class SetReferralCode:
    """Claims the wallet's one public referral code."""

    code: str
    """3 to 16 lowercase letters and digits."""
    INDEX: ClassVar[int] = 19
    KIND: ClassVar[str] = "setReferralCode"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP191

    def __post_init__(self) -> None:
        if not isinstance(self.code, str):
            raise TypeError("code must be a str")

    @classmethod
    def from_text(cls, text: str) -> SetReferralCode:
        """Drops a leading `@` and lowercases the code, as the chain expects."""
        return cls(code=text.strip().lstrip("@").lower())

    def serialize(self, serializer: Serializer) -> None:
        serializer.str(self.code)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(code=deserializer.str())

    def to_json(self) -> dict[str, Any]:
        return {"code": self.code}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(code=_fields(data, "code")["code"])


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimReferralRewards:
    """Moves all unclaimed referral rewards to the wallet's master account.
    EIP-712, signed by the wallet itself."""

    signature_chain_id: int = DEFAULT_SIGNATURE_CHAIN_ID
    """See `DEFAULT_SIGNATURE_CHAIN_ID`."""
    INDEX: ClassVar[int] = 20
    KIND: ClassVar[str] = "claimReferralRewards"
    SCHEME: ClassVar[SigningScheme] = SigningScheme.EIP712

    def __post_init__(self) -> None:
        _u64(self.signature_chain_id, "signature_chain_id")

    def serialize(self, serializer: Serializer) -> None:
        serializer.u64(self.signature_chain_id)

    @classmethod
    def deserialize(cls, deserializer: Deserializer) -> Self:
        return cls(signature_chain_id=deserializer.u64())

    def to_json(self) -> dict[str, Any]:
        return {"signatureChainId": self.signature_chain_id}

    @classmethod
    def from_json(cls, data: object) -> Self:
        return cls(signature_chain_id=_fields(data, "signatureChainId")["signatureChainId"])


# ─── The payload enum ────────────────────────────────────────────────────────

Payload = (
    PlaceOrder
    | ModifyOrderSize
    | CancelOrders
    | CancelByCloid
    | SetPositionTpSl
    | PlaceBracketOrder
    | AdjustIsolatedMargin
    | SetLeverage
    | SetMarginMode
    | CreateSubaccount
    | Transfer
    | RequestWithdrawal
    | RegisterTradingKey
    | RevokeTradingKey
    | RenameTradingKey
    | BindReferrer
    | VaultDeposit
    | VaultRequestWithdraw
    | VaultCompleteWithdraw
    | SetReferralCode
    | ClaimReferralRewards
)

#: Every payload, at the position of its BCS variant index. Payloads that need
#: a role on the chain are not part of this package.
PAYLOADS: tuple[type[Payload], ...] = (
    PlaceOrder,
    ModifyOrderSize,
    CancelOrders,
    CancelByCloid,
    SetPositionTpSl,
    PlaceBracketOrder,
    AdjustIsolatedMargin,
    SetLeverage,
    SetMarginMode,
    CreateSubaccount,
    Transfer,
    RequestWithdrawal,
    RegisterTradingKey,
    RevokeTradingKey,
    RenameTradingKey,
    BindReferrer,
    VaultDeposit,
    VaultRequestWithdraw,
    VaultCompleteWithdraw,
    SetReferralCode,
    ClaimReferralRewards,
)

if any(index != cls.INDEX for index, cls in enumerate(PAYLOADS)):
    raise RuntimeError("PAYLOADS must list each payload at its variant index")

_BY_KIND: dict[str, type[Payload]] = {cls.KIND: cls for cls in PAYLOADS}


def write_payload(serializer: Serializer, payload: Payload) -> None:
    """The variant index, then the payload's fields."""
    if not isinstance(payload, PAYLOADS):
        raise TypeError(f"not a payload: {type(payload).__name__}")
    serializer.variant_index(payload.INDEX)
    serializer.struct(payload)


def read_payload(deserializer: Deserializer) -> Payload:
    index = deserializer.variant_index()
    if index >= len(PAYLOADS):
        raise InvalidVariantError(f"no payload with variant index {index}")
    return deserializer.struct(PAYLOADS[index])


def payload_to_json(payload: Payload) -> dict[str, Any]:
    """The payload tagged by its camelCase name: `{"placeOrder": {...}}`."""
    return {payload.KIND: payload.to_json()}


def payload_from_json(data: object) -> Payload:
    kind, body = _tagged(data)
    cls = _BY_KIND.get(kind)
    if cls is None:
        raise ValueError(f"unknown payload {kind!r}")
    return cls.from_json(body)
