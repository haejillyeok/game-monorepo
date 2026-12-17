import asyncio
from threading import Event

from bootstrap.background import BackgroundJob, run_jobs


def test_startup_retries_until_success_while_periodic_job_continues():
    attempts = 0
    checks = 0
    done = Event()

    def recover():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("복구 실패")

    def sweep():
        nonlocal checks
        checks += 1
        if checks == 1:
            raise RuntimeError("검사 실패")
        if attempts >= 2 and checks >= 4:
            done.set()

    async def scenario():
        async with run_jobs(
            BackgroundJob(name="복구", action=recover, interval=0.01, repeat=False),
            BackgroundJob(name="검사", action=sweep, interval=0.01, repeat=True),
        ):
            assert await asyncio.to_thread(done.wait, 2)

    asyncio.run(scenario())
    assert attempts == 2
    assert checks >= 4


def test_shutdown_interrupts_long_delays():
    started = Event()
    unexpected = Event()

    async def scenario():
        async with run_jobs(
            BackgroundJob(name="복구", action=started.set, interval=60, repeat=False),
            BackgroundJob(name="검사", action=unexpected.set, interval=60, repeat=True),
        ):
            assert await asyncio.to_thread(started.wait, 1)

    asyncio.run(asyncio.wait_for(scenario(), timeout=2))
    assert not unexpected.is_set()
