from abc import ABC, abstractmethod


class IMainTradingStrategy(ABC):
    def __init__(self):
        self.tag = None
        self.strategy_pnl = None
        self.strategy = None
        self.trace = False
        self.skip_time_black_list = 0

    # @abstractmethod
    # async def on_candle_update(self, new_candle, enabled):
    #     pass

    # @abstractmethod
    # def log_exception(self, future):
    #     pass

    # @abstractmethod
    # async def start(self):
    #     pass

    @abstractmethod
    async def stop(self):
        pass

    # @abstractmethod
    # async def run(self):
    #     pass

    @abstractmethod
    async def on_position_update(self, order_response, position_response):
        pass

    @abstractmethod
    async def on_order_updated(self, order_response):
        pass

    @abstractmethod
    async def on_position_updated(self, position_response):
        pass

    @abstractmethod
    async def open_order(self, price, tp, sl):
        pass

    @abstractmethod
    async def cancel_pending_position(self):
        pass

    @abstractmethod
    async def check_pending_position(self, force):
        pass

    @abstractmethod
    async def update_position_to_open(self):
        pass

    @abstractmethod
    async def check_close_position(self, position_response, is_closed_all):
        pass

    @abstractmethod
    async def update_take_profit_and_stop_loss(self, adjustment):
        pass

    @abstractmethod
    async def schedule_update_tp_sl(self):
        pass

    # @abstractmethod
    # def isEmptyPosition(self):
    #     pass

    @abstractmethod
    def get_trade_type(self):
        pass

    # @abstractmethod
    # def calculate_sl_price(self, entry_price):
    #     pass
    #
    # @abstractmethod
    # def calculate_tp_price(self, open_price, entry_price):
    #     pass
