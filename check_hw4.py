import argparse

import logging
from decimal import Decimal, ROUND_HALF_UP

from prime.hw4_rates import get_rate, open_cache

from prime.hw4_payments import (
    get_period,
    load_postgres,
    get_clickhouse_client,
    load_clickhouse,
    fill_days,
    compare_days,
)

parser = argparse.ArgumentParser(description="Недельный отчет по выручке ПРАЙМ")
parser.add_argument("--variant", type=int, required=True)
args = parser.parse_args()

start, end, currency = get_period(args.variant)

pg = fill_days(load_postgres(start, end), start, end)

client = get_clickhouse_client()
try:
    ch = fill_days(load_clickhouse(client, start, end), start, end)
finally:
    client.close()

compare_days(pg, ch)

print("Дата | Попытки | Успешные платежи | Выручка в копейках")
for day, values in ch.items():
    print(day, *values, sep=" | ")

print("Данные PostgreSQL и ClickHouse совпали за", len(ch), "дней")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

print()
print("Дата UTC | Попытки | Успешные | Копейки | Рубли | Валюта | "
      "Дата курса | Руб. за единицу | Выручка в валюте | Причина пропуска")

db = open_cache()
try:
    for day, (attempts, successful, kopecks) in pg.items():
        rate_day, rate, reason = get_rate(db, day, currency)
        rubles = Decimal(kopecks) / 100

        foreign_revenue = ""
        if rate is not None:
            foreign_revenue = (rubles / rate).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        print(
            day, attempts, successful, kopecks, f"{rubles:.2f}", currency,
            rate_day or "", rate if rate is not None else "",
            foreign_revenue, reason,
            sep=" | ",
        )
finally:
    db.close()