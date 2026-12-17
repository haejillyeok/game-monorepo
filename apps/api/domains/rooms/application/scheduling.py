from dataclasses import dataclass
from math import isfinite
from typing import Protocol


@dataclass(frozen=True, kw_only=True)
class SchedulePolicy:
    """first_delay를 생략하면 지정된 기한에 처음 실행한다."""

    retry_interval: float
    first_delay: float | None = None

    def __post_init__(self):
        if not isfinite(self.retry_interval) or self.retry_interval <= 0:
            raise ValueError("재시도 간격은 양수여야 합니다.")
        if self.first_delay is not None and (not isfinite(self.first_delay) or self.first_delay < 0):
            raise ValueError("첫 실행 대기 시간은 0 이상이어야 합니다.")

    def first_run(self, deadline: float, now: float) -> float:
        return deadline if self.first_delay is None else min(deadline, now + self.first_delay)

    def next_run(self, deadline: float, now: float) -> float:
        retry = now + self.retry_interval
        return min(deadline, retry) if now < deadline else retry


class ScheduledWork(Protocol):
    @property
    def deadline(self) -> float: ...

    @property
    def policy(self) -> SchedulePolicy: ...

    def __hash__(self) -> int: ...


class RoomSchedule[Work: ScheduledWork]:
    """같은 작업의 예약은 유지하고 최신 목록에서 사라진 예약은 폐기한다."""

    def __init__(self):
        self._times: dict[Work, float] = {}

    def scheduled_at(self, job: Work) -> float | None:
        return self._times.get(job)

    def next_work(self, jobs: tuple[Work, ...], now: float) -> tuple[Work, float] | None:
        times = {}
        for job in jobs:
            at = self._times.get(job)
            times[job] = at if at is not None else job.policy.first_run(job.deadline, now)
        self._times = times
        return min(times.items(), key=lambda item: item[1], default=None)

    def reschedule(self, job: Work, now: float):
        self._times[job] = job.policy.next_run(job.deadline, now)
