"""Scheduled positions to exercise the audit trail. Times are not market signals."""

from cryptolab.strategy import Decision


class Strategy:
    def __init__(self, entry=12, exit=116, cycle=144):
        if not 0 <= entry < exit < cycle:
            raise ValueError("需要 0 ≤ entry < exit < cycle")
        self.entry, self.exit, self.cycle = entry, exit, cycle

    def on_bar(self, context):
        step = context.index % self.cycle
        target = int(self.entry <= step < self.exit)
        if step == self.entry:
            reason = "到达演示开仓时刻，提交多现货、空永续指令"
        elif step == self.exit:
            reason = "到达演示平仓时刻，提交两腿平仓指令"
        else:
            reason = (
                "尚在演示持有时段，维持仓位" if target else "等待下一个演示开仓时刻"
            )
        basis = (context.perp.close / context.spot.close - 1) * 10000
        return Decision(
            target, reason, {"周期内序号": step, "收盘基差 bp": round(basis, 3)}
        )
