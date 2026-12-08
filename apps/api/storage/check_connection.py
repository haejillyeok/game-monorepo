"""python -m storage.check_connection으로 설정된 DB 연결을 확인한다."""

if __name__ == "__main__":
    from sqlalchemy import text

    from storage.database import get_engine

    with get_engine().connect() as connection:
        print(connection.execute(text("SELECT 1 AS ok")).mappings().one())
