class PnlManager:
    def __init__(self, sum=0):
        self.sum = sum  # Tổng lợi nhuận
        self.win_count = 0  # Số lệnh thắng
        self.loss_count = 0  # Số lệnh thua

    def add_profit(self, value, is_closed_all):
        """Cập nhật tổng lợi nhuận và đếm số lệnh thắng/thua."""
        self.sum += value

        if is_closed_all:
            if value > 0:
                self.win_count += 1
            elif value < 0:
                self.loss_count += 1
        # print(f"Updated sum: {self.sum} | Wins: {self.win_count} | Losses: {self.loss_count}")

    def get_profit(self):
        """Trả về tổng lợi nhuận"""
        return self.sum

    def get_win_count(self):
        """Trả về số lệnh thắng"""
        return self.win_count

    def get_loss_count(self):
        """Trả về số lệnh thua"""
        return self.loss_count

    def clear(self):
        self.sum = 0
        self.win_count = 0
        self.loss_count = 0
