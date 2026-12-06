"""Bounded, read-only refresh orchestration for explicit KEY1 requests."""
import asyncio
from time import monotonic

# The provider service may acknowledge a request without fetching newer data.
# Never label update_entity as confirmed provider freshness.
POLL_DOMAINS = frozenset(("sensor", "binary_sensor", "weather", "switch", "light", "vacuum", "climate"))
HOME_KEYS = ("boiler", "boiler_forecast", "robot", "climate", "lights", "faults", "temperature", "humidity")
EXTERNAL_KEYS = ("travel", "fx", "fx_eur", "fx_boi")


def configured_entities(settings, parents=None):
    """Only configured read-only refresh targets; no guessed entity IDs."""
    result = {"weather": settings.get("weather_entity")}
    if parents:
        sources = parents.get("sources", {})
        result.update({key: sources.get(key) for key in (*EXTERNAL_KEYS, *HOME_KEYS)})
        result.update({"market_" + name: entity for name, entity in parents.get("market_entities", {}).items()})
        result.update({"light_" + str(i): entity for i, entity in enumerate(parents.get("light_entities", []))})
    result.update({"extra_" + str(i): entity for i, entity in enumerate(settings.get("manual_refresh_entities", []))})
    return {key: entity for key, entity in result.items()
            if isinstance(entity, str) and entity.partition(".")[0] in POLL_DOMAINS}


class RefreshPool:
    """Coalesce concurrent requests to the same upstream provider/HA entity."""
    def __init__(self):
        self.inflight = {}

    async def _run(self, operation, timeout):
        started = monotonic()
        try:
            async with asyncio.timeout(timeout):
                detail = await operation()
            result = {"status": detail or "requested"}
        except TimeoutError:
            result = {"status": "timeout"}
        except Exception:
            result = {"status": "failed"}
        result["seconds"] = round(monotonic() - started, 3)
        return result

    async def call(self, key, operation, timeout=10):
        task = self.inflight.get(key)
        if task is None:
            task = asyncio.create_task(self._run(operation, timeout))
            self.inflight[key] = task
            def cleanup(done):
                if self.inflight.get(key) is done:
                    self.inflight.pop(key, None)
            task.add_done_callback(cleanup)
        # Cancellation of a waiting screen must not cancel another screen's work.
        return await asyncio.shield(task)


async def run_jobs(jobs, timeout=16):
    """Run independent jobs concurrently, preserving completed results on timeout."""
    tasks = {name: asyncio.create_task(operation()) for name, operation in jobs.items()}
    if not tasks:
        return {}
    try:
        await asyncio.wait(tasks.values(), timeout=timeout)
        results = {}
        for name, task in tasks.items():
            if not task.done():
                results[name] = {"status": "deadline"}
            elif task.cancelled():
                results[name] = {"status": "cancelled"}
            else:
                try:
                    results[name] = task.result()
                except Exception:
                    results[name] = {"status": "failed"}
        return results
    finally:
        for task in tasks.values():
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
