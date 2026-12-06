import asyncio
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/trmnl_family_screen"))
from manual_refresh import RefreshPool, configured_entities, run_jobs

class ManualRefreshTests(unittest.IsolatedAsyncioTestCase):
    def test_targets_only_configured_readable_entities(self):
        settings = {"weather_entity": "weather.demo", "manual_refresh_entities": ["sensor.extra", "script.danger"]}
        parents = {"sources": {"travel": "sensor.route", "boiler": "switch.demo"},
                   "market_entities": {"INTC": "sensor.stock"}, "light_entities": ["light.demo"]}
        self.assertEqual(set(configured_entities(settings, parents).values()),
                         {"weather.demo", "sensor.extra", "sensor.route", "switch.demo", "sensor.stock", "light.demo"})
        self.assertNotIn("sensor.route", configured_entities(settings).values())

    async def test_parallel_and_failure_isolated(self):
        pool = RefreshPool()
        ready = asyncio.Event()
        async def first():
            await asyncio.wait_for(ready.wait(), .2)
            return "fetched"
        async def second():
            ready.set()
            raise ValueError("provider failure")
        result = await run_jobs({"a": lambda: pool.call("a", first),
                                 "b": lambda: pool.call("b", second)})
        self.assertEqual(result["a"]["status"], "fetched")
        self.assertEqual(result["b"]["status"], "failed")

    async def test_coalesce_and_deadline(self):
        pool = RefreshPool()
        calls = []
        async def operation():
            calls.append(1)
            await asyncio.sleep(.02)
            return "requested"
        a, b = await asyncio.gather(pool.call("same", operation), pool.call("same", operation))
        self.assertEqual(a, b)
        self.assertEqual(len(calls), 1)
        async def slow():
            await asyncio.sleep(1)
            return {}
        result = await run_jobs({"slow": slow}, timeout=.01)
        self.assertEqual(result["slow"]["status"], "deadline")
        result = await pool.call("timeout", slow, timeout=.01)
        self.assertEqual(result["status"], "timeout")
