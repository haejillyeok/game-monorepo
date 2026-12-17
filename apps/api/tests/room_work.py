import asyncio

from bootstrap.room_tasks import RoomTask
from domains.rooms.application.presence import RoomPresence


def sweep(presence: RoomPresence, room_id: str):
    """첫 재조회 시각만 당기고 작업 선택과 실행은 운영 루프에 맡긴다."""
    task = RoomTask(room_id, presence)
    jobs = presence.schedule(room_id) or ()
    delay = max((job.policy.first_delay or 0 for job in jobs), default=0)
    task.schedule.next_work(jobs, presence.clock() - delay)
    asyncio.run(task.run_ready())
