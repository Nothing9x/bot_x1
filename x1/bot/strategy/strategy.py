from x1.bot.common.trade_type import TradeType
from x1.bot.model.symbol import Symbol


class Strategy:
    def __init__(
            self, symbol, tradeType, interval, oc, extend, amount, takeProfit, reduceTp, ps=None, cs=None, win=None,
            lose=None, isRunning=True, leverage=None, maxVol=1000000, stop_loss=10, info: Symbol = None
    ):
        self.tag = f'{symbol}_{"LONG" if tradeType == TradeType.LONG else "SHORT"}'
        self.symbol = symbol
        self.tradeType = int(tradeType)
        self.interval = interval
        self.oc = oc
        self.extend = extend
        self.amount = amount
        self.takeProfit = takeProfit
        self.reduceTp = reduceTp
        self.win = win
        self.lose = lose
        self.totalPnl = 0
        self.isRunning = isRunning
        self.isActive = isRunning
        self.stop_loss = stop_loss
        self.info = info

    def __str__(self):
        return (f"Symbol={self.symbol}, TradeType={self.tradeType}, Interval={self.interval}, "
                f"OC={self.oc}, Extend={self.extend}, Amount={self.amount}, "
                f"TakeProfit={self.takeProfit}, ReduceTP={self.reduceTp}, PS={self.get_ps()}, CS={self.get_cs()}, LEV={self.get_leverage()}")

    def __del__(self):
        print("Strategy CLEAN")

    def trade_type(self, trade_type):
        self.tradeType = trade_type
        self.tag = f'{self.symbol}_{"LONG" if trade_type == TradeType.LONG else "SHORT"}_{self.oc}_{self.takeProfit}_{self.reduceTp}'

    def get_leverage(self):
        return min(self.info.max_leverage, 100)

    def get_max_vol(self):
        return self.info.max_vol

    def get_ps(self):
        return self.info.price_scale

    def get_cs(self):
        return self.info.contract_size

