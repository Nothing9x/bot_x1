import asyncio
import time
import traceback
from datetime import datetime

from x1.bot.common.interval import Interval
from x1.bot.common.trade_type import TradeType
from x1.bot.config.exchange_config import ExchangeConfig
from x1.bot.database.database_models import BotConfig
from x1.bot.exchange.trade.i_trade_client import ITradeClient
from x1.bot.exchange.trade.pnl_manager import PnlManager
from x1.bot.exchange.trade.position import Position
from x1.bot.exchange.trade.trade_side import TradeSide
from x1.bot.model.reposonse.gate_position_response import GatePositionResponse
from x1.bot.model.reposonse.i_order_response import IOrderResponse
from x1.bot.model.reposonse.i_position_response import IPositionResponse
from x1.bot.model.state.order_state import OrderState
from x1.bot.notification.notification_manager import TelegramMessageQueue
from x1.bot.strategy.strategy import Strategy
from x1.bot.trading.i_main_trading_strategy import IMainTradingStrategy
from x1.bot.utils import Utils
from x1.bot.utils.LoggerWrapper import LoggerWrapper
from x1.bot.utils.constants import Constants


class GateTradingStrategy(IMainTradingStrategy):

    def __init__(self, bot: BotConfig, log: LoggerWrapper,
                 strategy: Strategy, trade_client: ITradeClient,
                 telegramMessage: TelegramMessageQueue):
        super().__init__()
        self.tag = f"{strategy.tag}"
        self.log = log
        self.trade_client = trade_client
        self.strategy = strategy
        self.task_queue = asyncio.Queue()  # Hàng đợi để xử lý dữ liệu giá
        self.event_task = None
        self.cancel_task = None
        self.tp_sl_task = None
        self.temp_pnl = 0
        self.strategy_pnl = PnlManager()
        self.bot_pnl = PnlManager()
        self.user_pnl = PnlManager()
        self.ignore_time = int(time.time())
        self.open_position = Position()
        self.close_position = GatePositionResponse({})
        self.telegramMessage = telegramMessage
        self.skip_time = 0
        self.skip_time_black_list = 0
        self.bot = bot
        self.tp_order_id = None
        self.sl_order_id = None
        self.position_hold_vol = 0
        self.trace = False
        self.log.d(self.tag, f"Init {strategy}")

    async def stop(self):
        await Utils.stop_task(self.cancel_task)
        self.cancel_task = None
        await Utils.stop_task(self.tp_sl_task)
        self.tp_sl_task = None
        self.log.d(self.tag, "stop done")

    async def open_order(self, entry_price, take_profit, stop_loss):
        if time.time() < self.skip_time or time.time() < self.skip_time_black_list:
            self.log.d(self.tag, f"ignore_time open_order")
            return
        # if datetime.now().hour in self.bot.BLACK_LIST_TRADE_HOUR:
        #     self.log.d(self.tag, f"ignore_time black list trade hour: {datetime.now().hour}")
        #     return

        entry_price = round(entry_price, self.strategy.get_ps())
        self.log.i(self.tag,
                   f"TRY PLACE ORDER at price={entry_price}, PS: {self.strategy.get_ps()}, CS: {self.strategy.get_cs()}")

        if self.open_position.id is not None:
            self.log.e(self.tag, f"Exist a new order so ignore place another one")
            return
        amount = min(round(self.strategy.amount / (entry_price * self.strategy.get_cs())), self.strategy.get_max_vol())
        self.log.i(self.tag, f"TRY PLACE ORDER at amount={amount}")

        if amount == 0:
            return
        self.open_position = Position(
            oc=self.strategy.oc,
            symbol=self.strategy.symbol,
            entry_price=entry_price,
            amount=self.strategy.amount,
            init_TP=take_profit,
            take_profit=take_profit,
            tp=self.strategy.takeProfit,
            sl=self.strategy.stop_loss,
            reduce=self.strategy.reduceTp,
            stop_loss=stop_loss,
            timestamp=int(time.time()),
            position_type=self.strategy.tradeType
        )
        trade_side = TradeSide.OPEN_LONG if (self.strategy.tradeType == TradeType.LONG) else TradeSide.OPEN_SHORT
        self.log.i(self.tag, f"PLACE ORDER {self.open_position.get_tag()}")
        self.log.w(self.tag,
                   f"PLACE ORDER: price={entry_price}, vol={amount}, side={trade_side}, "
                   f"TP={self.open_position.init_TP}, SL={self.open_position.stop_loss}, leverage={self.strategy.get_leverage()}")

        # TODO Open new order
        self.open_position.id = await self.trade_client.send_order(symbol=self.strategy.symbol,
                                                                   price=entry_price,
                                                                   quantity=amount,
                                                                   side=trade_side,
                                                                   leverage=self.strategy.get_leverage(),
                                                                   ps=self.strategy.get_ps(),
                                                                   tag=f'{self.tag}_3')
        if self.open_position.id is not None:
            code = int(self.open_position.id)
            if code < 1000:
                self.strategy.info.max_leverage = code
                self.open_position.id = None
            elif code == 8819:
                self.strategy.isActive = False
                self.open_position.id = None
            elif code == 510:
                await asyncio.sleep(2)
                self.open_position.id = None
            else:
                self.log.w(self.tag, f"OPEN ORDER=[{self.open_position.id}]")
                self.cancel_task = asyncio.create_task(self.cancel_pending_position())
        else:
            self.skip_time = time.time() + 2
            mess = (f"⚠️ OPEN ORDER FAILED:\n"
                    f"{self.strategy.symbol}, Entry={entry_price}, "
                    f"init_TP={self.open_position.init_TP}, SL={self.open_position.stop_loss}\n")
            self.log.e(self.tag, "FAILED TO OPEN ORDER")
            await self.telegramMessage.send_message(mess, ExchangeConfig.TELEGRAM_CHAT_ID)

    async def _sleep_until_candle_close(self):
        sleep_duration = 2 * 60
        self.log.d(self.tag, f"Sleeping {round(sleep_duration, 2)}s until candle close")
        await asyncio.sleep(sleep_duration)

    async def cancel_pending_position(self):
        self.log.d(self.tag, "start cancel_pending_position")
        try:
            await self._sleep_until_candle_close()
            self.log.d(self.tag, "Candle changed -> cancel_pending_position")
            await self.check_pending_position(True)
        except asyncio.CancelledError:
            self.log.d(self.tag, "stop cancel_pending_position")

    async def check_pending_position(self, force_cancel):
        self.log.t(self.tag, "check_pending_position")
        open_position_id = self.open_position.id
        if open_position_id is None:
            self.log.t(self.tag, " not pending_position")
            return
        if (self.open_position.timestamp + Interval.to_seconds(self.strategy.interval) - 1) <= int(
                time.time()) or force_cancel:
            # TODO Cancel order
            self.log.d(self.tag, f"Cancel order: {open_position_id}")
            order_id = await self.trade_client.send_order(orderId=open_position_id,
                                                          leverage=self.strategy.get_leverage(),
                                                          tag=f'{self.tag}_4')
            if order_id is not None:
                code = int(order_id)
                if code == 2040 or code == 2041 or code == int(open_position_id):
                    if self.open_position.id == open_position_id:
                        self.open_position.id = None
                    self.log.d(self.tag, f"Cancel done: {order_id}")

    async def on_position_update(self, order_response: IOrderResponse, position_response: IPositionResponse):
        self.log.d(self.tag, f"on_stream_update: OrderResponse {order_response}, PositionResponse {position_response}")
        if order_response is not None:
            await self.on_order_updated(order_response)
        elif position_response:
            await self.on_position_updated(position_response)

    async def on_order_updated(self, order_response: IOrderResponse):
        self.log.d(self.tag, f"on_order_updated: self.order_id: {self.open_position.id}, "
                             f"order_response.orderId: {order_response.orderId}, "
                             f"order_response.state: {order_response.state}")
        if str(self.open_position.id) == order_response.orderId and order_response.dealAvgPrice > 0:
            self.open_position.entry_price = order_response.dealAvgPrice
            self.log.d(self.tag, f"Update entry_price {self.open_position.entry_price}")
        elif order_response.state == OrderState.COMPLETED:
            if order_response.orderId == str(self.tp_order_id) or str(self.sl_order_id) == str(
                    order_response.positionId):
                self.open_position.close_price = order_response.dealAvgPrice
                self.log.d(self.tag, f"Update close_price {self.open_position.close_price}")

    async def on_position_updated(self, position_response: IPositionResponse):
        if position_response.positionType != self.strategy.tradeType:
            return
        if position_response is None:
            self.log.e(self.tag, "on_position_updated: Received None as position_response")
            return
        self.log.d(self.tag,
                   f"on_position_updated: position_id={self.close_position.id} pos_id={position_response.id} "
                   f"holdVol={position_response.holdVol}, position_hold_vol: {self.position_hold_vol}")
        if self.position_hold_vol == 0 and position_response.holdVol != 0:
            # TODO notify open position
            self.position_hold_vol = position_response.holdVol
            self.close_position = position_response
            self.open_position.id = None
            if self.tp_sl_task is None:
                entry_price = position_response.openAvgPrice
                self.open_position.amount = int(entry_price * self.strategy.get_cs() * abs(position_response.holdVol))
                self.open_position.entry_price = entry_price
                await self.update_position_to_open()

        elif self.position_hold_vol != 0 and position_response.holdVol == 0:
            self.log.w(self.tag, f"CLOSE_POSITION ID: {self.close_position.id}")
            self.close_position.id = None
            self.tp_order_id = None
            self.position_hold_vol = 0
            await self.check_close_position(position_response, True)
        await asyncio.sleep(0.01)

    async def check_close_position(self, position_response: IPositionResponse, is_closed_all):
        pnl = position_response.realised
        self.strategy_pnl.add_profit(pnl, is_closed_all)
        self.bot_pnl.add_profit(pnl, is_closed_all)
        self.user_pnl.add_profit(pnl, is_closed_all)
        self.temp_pnl += pnl
        partial_pnl = "PARTIAL "
        if is_closed_all:
            if self.tp_sl_task:
                self.tp_sl_task.cancel()
                self.tp_sl_task = None
            partial_pnl = ""

        icon = "🏆" if position_response.realised > 0 else "😡"
        closed_time = datetime.fromtimestamp(position_response.updateTime / 1000).strftime("%Y-%m-%d %H:%M:%S")
        amount = self.strategy.amount
        icon_trade = "📈" if self.strategy.tradeType == TradeType.LONG > 0 else "📉"
        await self.telegramMessage.send_message(
            f"{icon_trade} {self.strategy.symbol} | {self.get_trade_type()}</b>\n"
            f"{self.strategy.interval} | Amount:{amount} OC:{self.open_position.oc} TP:{self.open_position.tp} RD:{self.open_position.reduce}\n"
            f"Open Time: {self.open_position.open_time}\n"
            f"Close Time: {closed_time}\n"
            f"Entry: {self.open_position.entry_price}, Closed: {self.open_position.close_price}\n"
            f"💰 {partial_pnl}PNL: {pnl}\n"
            f"<b>SUM: ${round(self.strategy_pnl.get_profit(), 3)} | Win: {self.strategy_pnl.get_win_count()} | Loss: {self.strategy_pnl.get_loss_count()} </b>\n"
            f"<b>TOTAL SUM: ${round(self.bot_pnl.get_profit(), 3)} | Win: {self.bot_pnl.get_win_count()} | Loss: {self.bot_pnl.get_loss_count()} </b>",
            ExchangeConfig.TELEGRAM_CHAT_ID)

        status = "WIN" if pnl > 0 else "LOSS"
        self.log.i(self.tag,
                   f">>>{status}<<< CLOSED POSITION [{self.strategy.interval}] [CLOSE_{self.get_trade_type()}] {self.strategy.symbol}: "
                   f"Position closed at {position_response.closeAvgPrice}, PNL: {pnl}")
        # if self.bot.DYNAMIC_BLACK_LIST and (self.temp_pnl < 0 - self.strategy.amount * self.strategy.stop_loss / 100
        #                                     or pnl < 0 - 0.9 * self.strategy.amount * self.strategy.stop_loss / 100):
        #     self.log.i(self.tag, f"This strategy reached stop loss, so ignore {self.bot.DYNAMIC_BLACK_TIME} mins")
        #     self.skip_time_black_list = time.time() + self.bot.DYNAMIC_BLACK_TIME * 60
        #     await self.telegramMessage.send_message(
        #         f"🚫 <b>Blacklisted in {self.bot.DYNAMIC_BLACK_TIME} mins</b>\n\n"
        #         f"➤ Symbol: {self.strategy.symbol}\n"
        #         f"➤ Type: <b>{self.get_trade_type()}</b>\n"
        #         f"➤ Temp PNL: <b>{self.temp_pnl}</b>",
        #         ExchangeConfig.TELEGRAM_CHAT_ID)
        #     self.temp_pnl = 0
        self.open_position.pnl = pnl
        self.strategy.totalPnl = self.strategy.totalPnl + pnl

    async def update_position_to_open(self):
        try:
            self.open_position.adjustment = (self.strategy.reduceTp / 100) * (
                    self.open_position.take_profit - self.open_position.entry_price)

            self.log.i(self.tag, f"PLACE INIT SL: {self.open_position.stop_loss}")
            trade_side = TradeSide.CLOSE_LONG if (self.strategy.tradeType == TradeType.LONG) else TradeSide.CLOSE_SHORT
            avg_price = (self.open_position.entry_price + self.open_position.stop_loss) / 2
            # TODO Place Init SL order
            self.sl_order_id = await self.trade_client.send_order(symbol=self.strategy.symbol,
                                                                  price=round(avg_price, self.strategy.get_ps()),
                                                                  stop_loss=round(self.open_position.stop_loss,
                                                                                  self.strategy.get_ps()),
                                                                  leverage=self.strategy.get_leverage(),
                                                                  quantity=self.close_position.holdVol,
                                                                  side=trade_side,
                                                                  tag=f'{self.tag}_5')
            self.log.i(self.tag, f"PLACE INIT SL ORDER ID: {self.sl_order_id}")
            self.tp_sl_task = asyncio.create_task(self.schedule_update_tp_sl())
            open_time = datetime.fromtimestamp(self.close_position.updateTime / 1000).strftime("%Y-%m-%d %H:%M:%S")
            self.open_position.open_time = open_time
            icon_trade = "📈" if self.strategy.tradeType == TradeType.LONG > 0 else "📉"
            mess = f"<b>🚀 {icon_trade} {self.strategy.symbol} | {self.get_trade_type()}</b>\n" \
                   f"{self.strategy.interval} | Amount:{self.strategy.amount} OC:{self.open_position.oc}" \
                   f" TP:{self.open_position.tp} RD:{self.open_position.reduce}\n" \
                   f"Time: {open_time}\n" \
                   f"Entry: {self.open_position.entry_price}, SL: {self.open_position.stop_loss}\n"

            self.log.i(self.tag,
                       f"OPENED Entry={self.open_position.entry_price}, "
                       f"TP={self.open_position.init_TP}, SL={self.open_position.stop_loss}")
            await self.telegramMessage.send_message(mess, ExchangeConfig.TELEGRAM_CHAT_ID)

        except Exception as e:
            traceback_str = traceback.format_exc()
            self.log.e(self.tag, f"update_position_to_open EXCEPTION: {traceback_str}\n{e}")
            await self.telegramMessage.send_message(f"<b>===EXCEPTION===</b>\n{traceback_str}",
                                                    ExchangeConfig.TELEGRAM_CHAT_ID)

    async def schedule_update_tp_sl(self):
        self.log.d(self.tag, f"start schedule_update_tp_sl")
        try:
            loop = True
            adjustment = self.open_position.adjustment
            sum_adjustment = 0.0
            while loop:
                await asyncio.sleep(0.1)
                self.tp_order_id = None
                # if not self.bot.ENABLED:
                #     await asyncio.sleep(10)
                #     continue
                loop = await self.update_take_profit_and_stop_loss(sum_adjustment)
                # if self.bot.TRADE_REDUCE_METHOD:
                #     adjustment *= self.bot.TRADE_REDUCE_PERCENT
                sum_adjustment += adjustment
                if loop:
                    await asyncio.sleep(Constants.TIME_UPDATE_TP_SL)  # Chạy mỗi phút
        except asyncio.CancelledError:
            self.log.d(self.tag, f"stop schedule_update_tp_sl")

    async def update_take_profit_and_stop_loss(self, sum_adjustment: float):
        try:
            if self.close_position.id is None:
                return False

            self.log.d(self.tag,
                       f"update_take_profit adjust={sum_adjustment} take_profit={self.open_position.take_profit}")
            off_set = 1 if self.strategy.tradeType == TradeType.LONG else -1
            new_tp_price = round(self.open_position.take_profit - sum_adjustment, self.strategy.get_ps())
            # Nếu giá không thay đổi thì tăng lên 1 đơn vị nhỏ nhất có thể
            # if self.bot.TRADE_DIF_REDUCE_METHOD:
            #     new_tp_price = round(self.open_position.take_profit, self.strategy.get_ps())
            #     if new_tp_price == old_tp_price:
            #         new_tp_price -= off_set / (10 ** self.strategy.get_ps())
            #         new_tp_price = round(new_tp_price, self.strategy.get_ps())

            if new_tp_price <= 0:
                self.log.e(self.tag, f"new_tp_price <= 0, not send update")
                return False
            if new_tp_price == self.open_position.current_tp and sum_adjustment > 0:
                self.log.d(self.tag, "Not send update same price!!")
                return True
            self.open_position.current_tp = new_tp_price
            # TODO Place TP and SL order
            if self.tp_order_id is not None:
                self.log.d(self.tag, f"Cancel old TP order: {self.tp_order_id}")
                canceled_order_id = await self.trade_client.send_order(orderId=self.tp_order_id,
                                                                       leverage=self.strategy.get_leverage(),
                                                                       tag=f'{self.tag}_4')
                self.log.d(self.tag, f"Cancel old TP order, response ID: {canceled_order_id}")
            trade_side = TradeSide.CLOSE_LONG if (self.strategy.tradeType == TradeType.LONG) else TradeSide.CLOSE_SHORT
            self.tp_order_id = await self.trade_client.send_order(symbol=self.strategy.symbol,
                                                                  price=self.open_position.entry_price,
                                                                  take_profit=round(self.open_position.current_tp,
                                                                                    self.strategy.get_ps()),
                                                                  tag=f'{self.tag}_5',
                                                                  leverage=self.strategy.get_leverage(),
                                                                  quantity=self.close_position.holdVol,
                                                                  side=trade_side)

            if self.tp_order_id is not None:
                if int(self.tp_order_id) == 2009 or int(self.tp_order_id) == 401:
                    self.log.w(self.tag,
                               f"CLOSE_POSITION ID: {self.close_position.id}, tp_order_id ERROR: {self.tp_order_id}")
                    self.close_position.id = None
                    self.tp_order_id = None
                    self.position_hold_vol = 0
                    if self.tp_sl_task:
                        self.tp_sl_task.cancel()
                        self.tp_sl_task = None
                    return False
                self.log.i(self.tag, f"PLACE NEW TP ORDER: {self.tp_order_id}")
            else:
                self.log.e(self.tag, f"FAILED TO PLACE NEW TP ORDER")

            return True
        except Exception as e:
            traceback_str = traceback.format_exc()
            self.log.e(self.tag, f"FAILED TO PLACE NEW TP ORDER EXCEPTION: {e}\n{traceback_str}")
            await self.telegramMessage.send_message(f"{traceback_str}", ExchangeConfig.TELEGRAM_CHAT_ID)
            return True

    def get_trade_type(self):
        if self.strategy.tradeType == TradeType.LONG:
            return "LONG"
        return "SHORT"

    def __del__(self):
        self.log.d(self.tag, "del done")
