"""lite 이미지에서 두 프로세스가 하나의 논리 CPU를 공유하도록 시작한다."""
import os
import sys


def start():
    if os.getenv("GAME_SINGLE_CPU") == "1":
        try:
            allowed = os.sched_getaffinity(0)
            os.sched_setaffinity(0, {min(allowed)})
        except (AttributeError, OSError) as exc:
            print(f"CPU 지정 없이 실행합니다. {exc}", file=sys.stderr)

    # Go 런타임이 스레드를 만들기 전에 적용한다. exec 후에도 PID와 CPU 설정은 유지된다.
    os.execv("/usr/local/bin/game", ["game"])


if __name__ == "__main__":
    start()
