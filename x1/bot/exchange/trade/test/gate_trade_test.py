# test_gate_orders.py
import asyncio


# conftest.py
import pytest

from x1.bot.database.database_models import BotConfig
from x1.bot.exchange.trade.gate_trade_client import GateTradeClient
from x1.bot.exchange.trade.trade_side import TradeSide
from x1.bot.notification.notification_manager import TelegramMessageQueue
from x1.bot.utils.Log import Log


@pytest.fixture(scope="session")
def log():
    return Log().init("test", "DEBUG")

@pytest.fixture
def bot_config():
    bot = BotConfig()
    bot.API_KEY = "8f7f4ee39ee2a15b1a30d153e8f70f4c"
    bot.SECRET_KEY = "f2d039ab1d46b3ecd59ab822fed5fc714258b9eeefa1f267ef6087477c3d8cff"
    bot.LEVERAGE = 5
    bot.PROXY = ""
    bot.DUAL_MODE = True
    return bot

@pytest.fixture
def tele(log):
    return TelegramMessageQueue(log=log, bot_token="bot_token")

@pytest.fixture
def trade_callback(log):
    return lambda ok: log.i("test", f"Trade callback called: {ok}")

@pytest.fixture
async def gate_client(bot_config, tele, log, trade_callback):
    client = GateTradeClient(bot_config, tele, log, trade_callback)
    await client.start()
    try:
        yield client
    finally:
        await client.stop()


@pytest.mark.asyncio
async def test_place_then_cancel(gate_client):
    symbol = "BTC_USDT"
    price = 87000
    quantity = 1
    side = TradeSide.OPEN_LONG

    order_id = await gate_client.send_order(
        symbol=symbol,
        price=price,
        quantity=quantity,
        leverage=5,
        side=side,
        tag="[TEST]",
    )
    print(f"order_id: {order_id}")
    assert order_id and isinstance(order_id, int)

    await asyncio.sleep(3)
    # ví dụ: nếu cancel dùng hàm riêng, thay dòng dưới cho phù hợp
    result = await gate_client.send_order(orderId=order_id)
    assert result

@pytest.mark.asyncio
async def test_place_order_and_tp(gate_client, log):
    symbol = "BTC_USDT"
    quantity = 1
    side = TradeSide.OPEN_LONG
    TP = 89000

    # Place market order
    order_id = await gate_client.send_order(
        symbol=symbol, price=0, quantity=quantity, side=side, tag="[TEST-IOC]"
    )
    log.i("TEST", f"order_id: {order_id}")
    assert order_id and isinstance(order_id, int)

    tp_side = TradeSide.CLOSE_LONG if (side == TradeSide.OPEN_LONG) else TradeSide.CLOSE_SHORT
    tp_order_id = await gate_client.send_order(
        symbol=symbol,
        quantity=quantity,
        side=tp_side,
        take_profit=TP,
        tag="[TEST_TP]",
    )
    log.i("TEST", f"tp_order_id: {tp_order_id}")
    assert tp_order_id and isinstance(tp_order_id, int)

@pytest.mark.asyncio
async def test_place_order_and_update_tp(gate_client, log):
    symbol = "BTC_USDT"
    quantity = 1
    side = TradeSide.OPEN_LONG
    TP = 120000
    TP2 = 118000

    # Place market order
    order_id = await gate_client.send_order(
        symbol=symbol, price=0, quantity=quantity, side=side, tag="[TEST-IOC]"
    )
    log.i("TEST", f"order_id: {order_id}")
    assert order_id and isinstance(order_id, int)

    # Place TP1
    tp_side = TradeSide.CLOSE_LONG if (side == TradeSide.OPEN_LONG) else TradeSide.CLOSE_SHORT
    tp_order_id = await gate_client.send_order(
        symbol=symbol,
        quantity=quantity,
        side=tp_side,
        take_profit=TP,
        tag="[TEST_TP]",
    )
    log.i("TEST", f"tp_order_id: {tp_order_id}")
    assert tp_order_id and isinstance(tp_order_id, int)

    # Cancel TP1
    await asyncio.sleep(5)
    cancel_tp1_id = await gate_client.send_order(orderId=tp_order_id)
    log.i("TEST", f"cancel_tp1_order_id: {cancel_tp1_id}")
    assert cancel_tp1_id and isinstance(cancel_tp1_id, int)

    # Place TP2
    await asyncio.sleep(5)
    tp_side = TradeSide.CLOSE_LONG if (side == TradeSide.OPEN_LONG) else TradeSide.CLOSE_SHORT
    tp_order_id_2 = await gate_client.send_order(
        symbol=symbol,
        quantity=quantity,
        side=tp_side,
        take_profit=TP2,
        tag="[TEST_TP]",
    )
    log.i("TEST", f"tp_order_id_2: {tp_order_id_2}")
    assert tp_order_id and isinstance(tp_order_id_2, int)


@pytest.mark.asyncio
async def test_place_order_and_sl(gate_client, log):
    symbol = "BTC_USDT"
    quantity = 1
    side = TradeSide.OPEN_LONG
    SL = 112000
    entry_price = 113000

    # Place market order
    order_id = await gate_client.send_order(
        symbol=symbol, price=0, quantity=quantity, side=side, tag="[TEST-IOC]"
    )
    log.i("TEST", f"order_id: {order_id}")
    assert order_id and isinstance(order_id, int)

    # Place SL
    tp_side = TradeSide.CLOSE_LONG if (side == TradeSide.OPEN_LONG) else TradeSide.CLOSE_SHORT
    sl_order_id = await gate_client.send_order(
        symbol=symbol,
        price=entry_price,
        quantity=quantity,
        side=tp_side,
        stop_loss=SL,
        tag="[TEST_SL]",
    )
    log.i("TEST", f"sl_order_id: {sl_order_id}")
    assert sl_order_id and isinstance(sl_order_id, int)

@pytest.mark.asyncio
async def test_close_all(gate_client, log):
    symbol = "BTC_USDT"
    quantity = 1
    side = TradeSide.OPEN_LONG
    price = 110000
    SL = 112000
    TP = 120000
    entry_price = 113000

    # Place pending order
    order_id = await gate_client.send_order(
        symbol=symbol,
        price=price,
        quantity=quantity,
        leverage=5,
        side=side,
        tag="[TEST]",
    )
    assert order_id and isinstance(order_id, int)

    # Place market order
    order_id = await gate_client.send_order(
        symbol=symbol, price=0, quantity=quantity, side=side, tag="[TEST-IOC]"
    )
    log.i("TEST", f"order_id: {order_id}")
    assert order_id and isinstance(order_id, int)

    # Place TP1
    tp_side = TradeSide.CLOSE_LONG if (side == TradeSide.OPEN_LONG) else TradeSide.CLOSE_SHORT
    tp_order_id = await gate_client.send_order(
        symbol=symbol,
        quantity=quantity,
        side=tp_side,
        take_profit=TP,
        tag="[TEST_TP]",
    )
    log.i("TEST", f"tp_order_id: {tp_order_id}")
    assert tp_order_id and isinstance(tp_order_id, int)

    # Place SL
    tp_side = TradeSide.CLOSE_LONG if (side == TradeSide.OPEN_LONG) else TradeSide.CLOSE_SHORT
    sl_order_id = await gate_client.send_order(
        symbol=symbol,
        price=entry_price,
        quantity=quantity,
        side=tp_side,
        stop_loss=SL,
        tag="[TEST_SL]",
    )
    log.i("TEST", f"sl_order_id: {sl_order_id}")
    assert sl_order_id and isinstance(sl_order_id, int)

    await asyncio.sleep(5)
    await gate_client.close_all_positions_and_orders()