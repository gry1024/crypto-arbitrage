"""Copy this file and point the config's strategy field to the new path."""

from cryptolab.strategy import Context, Decision


class Strategy:
    def __init__(self, **parameters):
        pass

    def on_bar(self, context: Context) -> Decision:
        return Decision(0, "空仓模板，等待研究者接入交易规则")
