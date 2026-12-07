"""운영 컨테이너에서 python -m d1으로 D1 연결을 확인한다."""

if __name__ == "__main__":
    from storage.d1 import _query

    print(_query("SELECT 1 AS ok"))
