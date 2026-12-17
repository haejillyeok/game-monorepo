from dataclasses import dataclass

import pytest

from domains.rooms.application.scheduling import RoomSchedule, SchedulePolicy


@dataclass(frozen=True)
class Deadline:
    deadline: float
    policy: SchedulePolicy


def test_schedule_accepts_work_without_room_or_kind():
    timer = Deadline(12, SchedulePolicy(retry_interval=4))
    poll = Deadline(20, SchedulePolicy(first_delay=1, retry_interval=3))
    jobs = (timer, poll)
    schedule = RoomSchedule[Deadline]()

    assert schedule.next_work(jobs, 10) == (poll, 11)
    assert schedule.next_work(jobs, 10.9) == (poll, 11)
    schedule.reschedule(poll, 11)
    assert schedule.next_work(jobs, 11) == (timer, 12)
    schedule.reschedule(timer, 12)
    assert schedule.next_work(jobs, 12) == (poll, 14)
    assert schedule.scheduled_at(timer) == 16


def test_deadline_caps_polling_but_expired_work_does_not_spin():
    job = Deadline(21, SchedulePolicy(first_delay=5, retry_interval=3))
    schedule = RoomSchedule[Deadline]()
    assert schedule.next_work((job,), 20) == (job, 21)
    schedule.reschedule(job, 21)
    assert schedule.next_work((job,), 21) == (job, 24)
    assert schedule.next_work((), 21) is None
    assert schedule.scheduled_at(job) is None


def test_replaced_deadline_drops_previous_retry():
    policy = SchedulePolicy(retry_interval=10)
    old, new = Deadline(5, policy), Deadline(8, policy)
    schedule = RoomSchedule[Deadline]()
    schedule.reschedule(old, 5)
    assert schedule.next_work((new,), 6) == (new, 8)
    assert schedule.scheduled_at(old) is None


@pytest.mark.parametrize("interval", [0, -1, float("nan"), float("inf")])
def test_invalid_retry_interval(interval):
    with pytest.raises(ValueError):
        SchedulePolicy(retry_interval=interval)


def test_immediate_first_run_and_invalid_delay():
    assert SchedulePolicy(first_delay=0, retry_interval=1).first_run(10, 3) == 3
    with pytest.raises(ValueError):
        SchedulePolicy(first_delay=-1, retry_interval=1)
