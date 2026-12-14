"""进程级高德请求排队；兼容同一进程的多个 asyncio 事件循环。"""
import asyncio
from collections import deque
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic


@dataclass
class _Lane:
    next_slot: float = 0.0
    waiters: deque = field(default_factory=deque)


class AmapQueueFull(Exception):
    """队列已满或等不到发请求的时间，未调用供应商。"""


class AmapRateLimiter:
    def __init__(self, *, rates=None, default_rate=2.0, max_pending=80):
        self._rates = dict(rates or {})
        self._default_rate = default_rate
        if default_rate <= 0 or any(rate <= 0 for rate in self._rates.values()):
            raise ValueError("rate must be positive")
        self._max_pending = max_pending
        self._lanes = {}
        self._lock = Lock()

    async def wait(self, service: str, *, timeout: float = 20.0, priority: bool = False) -> int:
        """按实际接口的队列领取发送时隙；返回排队毫秒数。"""
        start = monotonic()
        ticket = (object(), start, priority)
        deadline = start + timeout
        with self._lock:
            lane = self._lanes.setdefault(service, _Lane())
            if len(lane.waiters) >= self._max_pending:
                raise AmapQueueFull(service)
            lane.waiters.append(ticket)
        try:
            while True:
                with self._lock:
                    now = monotonic()
                    remaining = deadline - now
                    if remaining <= 0:
                        raise AmapQueueFull(service)
                    # 已久等的请求提升优先级，避免备选查询一直被新景点插队。
                    head = lane.waiters[0]
                    if not head[2] and now - head[1] < 4:
                        head = next((item for item in lane.waiters if item[2]), head)
                    is_first = head is ticket
                    if is_first and now >= lane.next_slot:
                        lane.waiters.remove(ticket)
                        lane.next_slot = now + 1.0 / self._rates.get(service, self._default_rate)
                        return round((now - start) * 1000)
                    delay = min(remaining, lane.next_slot - now if is_first else 0.05)
                # 不在异步等待期间持锁；线程里的地图调用也使用同一队列。
                await asyncio.sleep(max(0, delay))
        finally:
            with self._lock:
                try:
                    lane.waiters.remove(ticket)
                except ValueError:
                    pass


def _configured_poi_rate():
    import os
    try:
        return max(0.5, min(3.0, float(os.getenv("AMAP_POI_QPS", "2"))))
    except ValueError:
        return 2.0


# 所有 Web 服务调用共用此实例；包括线程中的同步兼容入口。
amap_slots = AmapRateLimiter(rates={"poi_search": _configured_poi_rate()})


class InFlightRequests:
    """跨事件循环合并尚未完成的相同请求，不缓存响应或失败。"""
    def __init__(self):
        self._guard = Lock()
        self._pending = {}

    async def run(self, key, send, on_join=lambda: None):
        import copy
        from concurrent.futures import Future
        with self._guard:
            flight = self._pending.get(key)
            leader = flight is None
            if leader:
                flight = self._pending[key] = Future()
        if not leader:
            on_join()
            # 一个请求方取消不能取消所有等待者。
            return copy.deepcopy(await asyncio.shield(asyncio.wrap_future(flight)))
        try:
            result = await send()
            flight.set_result(copy.deepcopy(result))
            return result
        except BaseException as exc:
            flight.set_exception(exc)
            raise
        finally:
            with self._guard:
                self._pending.pop(key, None)


amap_flights = InFlightRequests()
