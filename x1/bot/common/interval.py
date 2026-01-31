
class Interval:
    Min1 = "Min1"
    Min5 = "Min5"
    Min10 = "Min10"
    Min15 = "Min15"
    Min30 = "Min30"

    @staticmethod
    def to_seconds(interval: str):
        mapping = {
            Interval.Min1: 60,
            Interval.Min5: 300,
            Interval.Min10: 600,
            Interval.Min15: 900,
            Interval.Min30: 1800
        }
        if interval not in mapping:
            raise ValueError(f"Unknown interval: {interval}")
        return mapping[interval]