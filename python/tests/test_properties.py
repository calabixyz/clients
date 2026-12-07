"""Generated payloads: every payload survives JSON and BCS round trips, inside
a full envelope, and the bytes read back are the bytes written."""

import json
from decimal import Decimal
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from calabi_client import ChainId, SignedTransaction, Transaction
from calabi_client.tx import (
    PAYLOADS,
    AdjustIsolatedMargin,
    BindReferrer,
    CancelByCloid,
    CancelOrders,
    ClaimReferralRewards,
    CreateSubaccount,
    Limit,
    LimitExecution,
    Market,
    MarketExecution,
    ModifyOrderSize,
    OrderRequest,
    Payload,
    PlaceBracketOrder,
    PlaceOrder,
    RegisterTradingKey,
    RenameTradingKey,
    RequestWithdrawal,
    RevokeTradingKey,
    SetLeverage,
    SetMarginMode,
    SetPositionTpSl,
    SetReferralCode,
    StopLoss,
    TakeProfit,
    Transfer,
    Trigger,
    VaultCompleteWithdraw,
    VaultDeposit,
    VaultRequestWithdraw,
    payload_from_json,
    payload_to_json,
)
from calabi_client.types import MarginMode, OrderSide, TimeInForce

u64 = st.integers(0, 2**64 - 1)
addresses = st.binary(min_size=20, max_size=20).map(lambda raw: "0x" + raw.hex())
# Any sign, size and scale, so trailing zeros (`0.50`) are covered.
decimals = st.builds(
    lambda digits, scale: Decimal(digits).scaleb(-scale),
    st.integers(-(10**30), 10**30),
    st.integers(0, 18),
)
nonzero_decimals = decimals.filter(lambda value: not value.is_zero())
texts = st.text(max_size=40)

executions = st.one_of(
    st.builds(MarketExecution, max_slippage=decimals),
    st.builds(LimitExecution, price=decimals),
)
triggers = st.builds(Trigger, trigger_price=decimals, execution=executions)
order_types = st.one_of(
    st.builds(Market, max_slippage=decimals),
    st.builds(Limit, price=decimals),
    st.builds(StopLoss, trigger=triggers),
    st.builds(TakeProfit, trigger=triggers),
)
orders = st.builds(
    OrderRequest,
    market_id=u64,
    side=st.sampled_from(OrderSide),
    size=decimals,
    order_type=order_types,
    time_in_force=st.sampled_from(TimeInForce),
    reduce_only=st.booleans(),
    client_order_id=st.none() | u64,
)

STRATEGIES: dict[type[Any], st.SearchStrategy[Any]] = {
    PlaceOrder: st.builds(PlaceOrder, orders=st.lists(orders, max_size=4).map(tuple)),
    ModifyOrderSize: st.builds(ModifyOrderSize, order_id=u64, size=decimals),
    CancelOrders: st.builds(
        CancelOrders,
        order_ids=st.lists(u64, max_size=5).map(tuple),
        cancel_all=st.booleans(),
        market_id=st.none() | u64,
    ),
    CancelByCloid: st.builds(CancelByCloid, client_order_ids=st.lists(u64, max_size=5).map(tuple)),
    SetPositionTpSl: st.builds(
        SetPositionTpSl,
        market_id=u64,
        take_profit=st.none() | triggers,
        stop_loss=st.none() | triggers,
    ),
    PlaceBracketOrder: st.builds(
        PlaceBracketOrder,
        order=orders,
        take_profit=st.none() | triggers,
        stop_loss=st.none() | triggers,
    ),
    AdjustIsolatedMargin: st.builds(
        AdjustIsolatedMargin, account=addresses, market_id=u64, amount=decimals
    ),
    SetLeverage: st.builds(SetLeverage, account=addresses, market_id=u64, leverage=decimals),
    SetMarginMode: st.builds(
        SetMarginMode, account=addresses, market_id=u64, margin_mode=st.sampled_from(MarginMode)
    ),
    CreateSubaccount: st.builds(CreateSubaccount, account=addresses),
    Transfer: st.builds(
        Transfer,
        from_=addresses,
        to=addresses,
        amount=decimals,
        asset_id=u64,
        signature_chain_id=u64,
    ),
    RequestWithdrawal: st.builds(
        RequestWithdrawal, amount=decimals, asset_id=u64, signature_chain_id=u64
    ),
    RegisterTradingKey: st.builds(
        RegisterTradingKey,
        account=addresses,
        trading_key=addresses,
        name=texts,
        signature_chain_id=u64,
    ),
    RevokeTradingKey: st.builds(
        RevokeTradingKey, account=addresses, trading_key=addresses, signature_chain_id=u64
    ),
    RenameTradingKey: st.builds(
        RenameTradingKey,
        account=addresses,
        trading_key=addresses,
        name=texts,
        signature_chain_id=u64,
    ),
    BindReferrer: st.builds(BindReferrer, referrer=addresses, signature_chain_id=u64),
    VaultDeposit: st.builds(VaultDeposit, amount=decimals),
    VaultRequestWithdraw: st.builds(VaultRequestWithdraw, amount=st.none() | nonzero_decimals),
    VaultCompleteWithdraw: st.builds(VaultCompleteWithdraw, withdrawal_id=u64),
    SetReferralCode: st.builds(SetReferralCode, code=texts),
    ClaimReferralRewards: st.builds(ClaimReferralRewards, signature_chain_id=u64),
}

payloads = st.one_of(*(STRATEGIES[cls] for cls in PAYLOADS))
transactions = st.builds(
    Transaction,
    account=addresses,
    nonce=u64,
    expires_at=u64,
    chain_id=st.sampled_from(ChainId),
    payload=payloads,
)


def test_every_payload_has_a_strategy() -> None:
    assert set(STRATEGIES) == set(PAYLOADS)


@given(payloads)
def test_payload_json_round_trip(payload: Payload) -> None:
    data = payload_to_json(payload)
    # Through text, as it is sent.
    again = payload_from_json(json.loads(json.dumps(data)))
    assert again == payload
    assert payload_to_json(again) == data


@given(transactions)
def test_signing_bytes_round_trip(transaction: Transaction) -> None:
    data = transaction.signing_bytes()
    decoded = Transaction.from_signing_bytes(data)
    assert decoded == transaction
    assert decoded.signing_bytes() == data
    assert payload_to_json(decoded.payload) == payload_to_json(transaction.payload)
    assert data[38] == transaction.payload.INDEX


@given(transactions, st.binary(min_size=65, max_size=65))
def test_request_json_round_trip(transaction: Transaction, signature: bytes) -> None:
    signed = transaction.with_signature(signature)
    request = json.loads(json.dumps(signed.to_json()))
    assert SignedTransaction.from_json(request) == signed


@given(transactions, st.data())
def test_truncated_bytes_are_refused(transaction: Transaction, data: st.DataObject) -> None:
    encoded = transaction.signing_bytes()
    cut = data.draw(st.integers(0, len(encoded) - 1))
    try:
        decoded = Transaction.from_signing_bytes(encoded[:cut])
    except (ValueError, TypeError):
        return
    # A shorter prefix can only decode if it is itself a whole transaction,
    # which BCS rules out: every field has a fixed or prefixed length.
    raise AssertionError(f"decoded {decoded} from {cut} of {len(encoded)} bytes")
