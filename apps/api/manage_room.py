import argparse

from sqlalchemy.orm import Session

from bootstrap.rooms import get_room_service
from domains.rooms.application.maintenance import inspect_room
from domains.rooms.domain.errors import RoomNotFoundError, RoomVersionConflictError
from storage.database import get_engine


def main():
    parser = argparse.ArgumentParser(description="격리 객실 점검 및 폐쇄")
    parser.add_argument("room_id", help="점검할 객실 ID")
    parser.add_argument("--archive-version", type=int, help="점검한 버전과 일치하면 폐쇄")
    args = parser.parse_args()

    try:
        with Session(get_engine()) as session:
            result = inspect_room(
                get_room_service(session), args.room_id, archive_version=args.archive_version,
            )
    except (RoomNotFoundError, RoomVersionConflictError) as exc:
        parser.error(exc.detail)

    if result.reason is None:
        if args.archive_version is not None:
            parser.error("정상 객실은 폐쇄할 수 없습니다.")
        print(f"버전 {result.version} / 정상")
    elif args.archive_version is None:
        print(f"버전 {result.version} / {result.reason}")
    else:
        print(f"버전 {result.version}의 객실을 폐쇄했습니다.")


if __name__ == "__main__":
    main()
