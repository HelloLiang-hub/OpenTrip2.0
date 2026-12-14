"""Per-run guard shared by provider tools and the final verification pass."""
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import monotonic

@dataclass
class RunBudget:
    caps: dict = field(default_factory=lambda: {"amap": 85, "tavily": 12, "model": 9})
    counts: dict = field(default_factory=dict)
    amap_cache: dict = field(default_factory=dict)
    started: float = field(default_factory=monotonic)
    cache_hits: int = 0
    mode: str = "plan"

    def can_take(self, provider):
        """查询剩余时间和供应商预算，不产生一次实际调用。"""
        # 试算不能花光最终核验所需的高德预算。
        reserve = 12 if provider == "amap" and self.mode == "tool" else 0
        return monotonic() - self.started <= 230 and self.counts.get(provider, 0) < self.caps[provider] - reserve

    def take(self, provider):
        """发送前占用一次真实请求额度。"""
        if not self.can_take(provider):
            return False
        self.counts[provider] = self.counts.get(provider, 0) + 1
        return True

budget = ContextVar("agent_run_budget", default=None)
