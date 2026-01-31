import json
from collections import deque
from dataclasses import dataclass, field

@dataclass
class Position:
    STATE_NONE = 0
    STATE_PLACING_ORDER = 1
    STATE_OPEN = 2
    STATE_CLOSING = 3
    STATE_CLOSED = 4

    state = STATE_NONE
    id = None
    symbol: str = ""
    oc: float = 0.0
    entry_price: float = 0.0
    close_price: float = 0.0
    amount: float = 0.0
    tp: int = 0.0
    take_profit: float = 0.0
    current_tp: float = 0.0
    stop_loss: float = 0.0
    position_type: int = 0
    timestamp: int = 0
    max_loss_price: float = 0.0
    adjustment = 0.0
    pnl: float = 0.0
    vps_ratio: float = 0.0 # Volume per second ratio compare with previous candle
    candles: deque = field(default_factory=lambda: deque(maxlen=20))  # 🔥 Lưu 10 cây nến gần nhất
    init_TP: float = None
    sl: int = 10
    reduce: int = 5
    open_time: str = ""
    close_time: str = ""

    def to_dict(self):
        """Chuyển đổi position thành dictionary để lưu database"""
        return {
            "state": self.state,
            "symbol": self.symbol,
            "entry_price": self.entry_price,
            "amount": self.amount,
            "take_profit": self.take_profit,
            "position_type": self.position_type,
            "timestamp": self.timestamp,
            "max_loss_price": self.max_loss_price,
            "pnl": self.pnl,
            "candles": json.dumps([vars(c) for c in self.candles])  # 🔥 Lưu candles dạng JSON
        }

    def average_range_change(self):
        if not self.candles:
            return 0.0

        changes = [abs(100 * (c.high - c.low) / c.low) for c in self.candles if c.low != 0]
        return sum(changes) / len(changes) if changes else 0.0

    def __str__(self):
        """Chuyển position thành chuỗi dễ đọc"""
        state_names = {
            self.STATE_NONE: "NONE",
            self.STATE_PLACING_ORDER: "PLACING_ORDER",
            self.STATE_OPEN: "OPEN",
            self.STATE_CLOSING: "CLOSING",
            self.STATE_CLOSED: "CLOSED",
        }
        candles_str = json.dumps([c.to_dict() for c in list(self.candles)[-2:]],
                                 indent=2)  # Sử dụng to_dict() thay vì vars()
        return (
            f"🔹 Position ({state_names.get(self.state, 'UNKNOWN')})\n"
            f"  - Symbol       : {self.symbol}\n"
            f"  - Entry Price  : {self.entry_price}\n"
            f"  - Amount       : {self.amount}\n"
            f"  - Take Profit  : {self.take_profit}\n"
            f"  - Position Type: {'LONG' if self.position_type == 1 else 'SHORT'}\n"
            f"  - Timestamp    : {self.timestamp}\n"
            f"  - Max loss     : {self.max_loss_price}\n"
            f"  - Max loss PNL : {self.max_loss_pnl()}\n"
            f"  - PNL          : {self.pnl}\n"
            f"  - Avg Range (%) : {self.average_range_change():.2f}\n"
            f"  - Candles (Last 2):\n{candles_str}\n"
        )

    def max_loss_pnl(self):
        return abs((self.max_loss_price - self.entry_price)/ self.entry_price)* self.amount

    def get_tag(self):
        return f"OC={self.oc} TP={self.tp} SL={self.sl} REDUCE={self.reduce}"
