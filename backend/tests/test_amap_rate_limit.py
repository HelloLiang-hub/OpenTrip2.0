import asyncio
import unittest
from time import monotonic

from backend.app.services.amap_rate_limit import AmapQueueFull, AmapRateLimiter


class TestAmapRateLimiter(unittest.IsolatedAsyncioTestCase):
    async def test_path_shares_limit_across_loops(self):
        limiter = AmapRateLimiter(default_rate=20)
        async def mark():
            await limiter.wait("poi")
            return monotonic()
        first, second = sorted(await asyncio.gather(mark(), asyncio.to_thread(lambda: asyncio.run(mark()))))
        self.assertGreaterEqual(second - first, 0.045)

    async def test_distinct_interfaces_do_not_queue_together(self):
        limiter = AmapRateLimiter(default_rate=2)
        await limiter.wait("poi")
        await limiter.wait("district", timeout=0.1)
        with self.assertRaises(AmapQueueFull):
            await limiter.wait("poi", timeout=0.1)

    async def test_cancelled_request_does_not_block_queue(self):
        limiter = AmapRateLimiter(default_rate=10)
        await limiter.wait("poi")
        task = asyncio.create_task(limiter.wait("poi"))
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await limiter.wait("poi", timeout=0.5)

    async def test_priority_and_independent_retries(self):
        limiter = AmapRateLimiter(default_rate=20)
        await limiter.wait("poi")
        order = []
        async def mark(priority):
            await limiter.wait("poi", priority=priority)
            order.append(priority)
        optional = asyncio.create_task(mark(False))
        await asyncio.sleep(0)
        await asyncio.gather(optional, mark(True))
        self.assertEqual(order, [True, False])

    async def test_concurrent_duplicate_only_sends_once(self):
        from backend.app.services.amap_rate_limit import InFlightRequests
        group = InFlightRequests()
        count = 0
        async def call():
            nonlocal count
            count += 1
            await asyncio.sleep(0.08)
            return {"pois": [1]}
        first, second = await asyncio.gather(
            group.run("poi-dali", call),
            asyncio.to_thread(lambda: asyncio.run(group.run("poi-dali", call))),
        )
        self.assertEqual(count, 1)
        self.assertEqual(first, second)
        self.assertIsNot(first, second)
