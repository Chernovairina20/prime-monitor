import os

from dotenv import load_dotenv

from datetime import date, datetime, time, timedelta, timezone


def get_period(variant):
    if variant < 1:
        raise ValueError("Номер варианта должен быть положительным")

    first_day = date(2025, 4, 7) + timedelta(days=variant - 1)
    end_day = first_day + timedelta(days=7)
    currency = ("USD", "CNY", "JPY")[(variant - 1) % 3]
    return first_day, end_day, currency


def query_postgres(connection, first_day, end_day):
    from sqlalchemy import text
    sql = text("""
        SELECT
            (paid_at AT TIME ZONE 'UTC')::date AS day,
            COUNT(*) AS attempts,
            COUNT(*) FILTER (WHERE status = 'success') AS successful,
            CAST(
                COALESCE(SUM(amount) FILTER (WHERE status = 'success'), 0) * 100
                AS BIGINT
            ) AS revenue_kopecks
        FROM prime.payments
        WHERE paid_at >= :start AND paid_at < :end
        GROUP BY 1
        ORDER BY 1
    """)

    params = {
        "start": datetime.combine(first_day, time.min, tzinfo=timezone.utc),
        "end": datetime.combine(end_day, time.min, tzinfo=timezone.utc),
    }

    return connection.execute(sql, params).all()


def load_postgres(first_day, end_day):
    from prime.config import get_engine

    with get_engine().connect() as connection:
        return query_postgres(connection, first_day, end_day)

def get_clickhouse_client():
    import clickhouse_connect
    load_dotenv(".env")
    return clickhouse_connect.get_client(
        host=os.environ["CH_HOST"],
        port=int(os.environ["CH_PORT"]),
        username=os.environ["CH_USER"],
        password=os.environ["CH_PASSWORD"],
        secure=True,
    )


def load_clickhouse(client, first_day, end_day):
    sql = """
        SELECT
            toDate(paid_at, 'UTC') AS day,
            count() AS attempts,
            countIf(status = 'success') AS successful,
            toInt64(sumIf(amount, status = 'success') * 100) AS revenue_kopecks
        FROM prime.payments
        WHERE paid_at >= toDateTime({start:Date}, 'UTC')
          AND paid_at < toDateTime({end:Date}, 'UTC')
        GROUP BY day
        ORDER BY day
    """

    params = {"start": first_day, "end": end_day}
    return client.query(sql, parameters=params).result_rows


def fill_days(rows, first_day, end_day):
    daily = {day: (attempts, successful, kopecks)
             for day, attempts, successful, kopecks in rows}

    result = {}
    day = first_day
    while day < end_day:
        result[day] = daily.get(day, (0, 0, 0))
        day += timedelta(days=1)
    return result


def compare_days(postgres, clickhouse):
    for day in postgres:
        if postgres[day] != clickhouse[day]:
            raise ValueError(
                f"{day}: PostgreSQL {postgres[day]}, ClickHouse {clickhouse[day]}"
            )