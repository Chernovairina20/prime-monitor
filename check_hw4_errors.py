from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from tempfile import TemporaryDirectory

import requests_mock

from prime.hw4_payments import fill_days, get_period, load_postgres
from prime.hw4_rates import CBR_URL, get_rate, open_cache


start, end, currency = get_period(5)
payments = fill_days(load_postgres(start, end), start, end)
test_day = date(2025, 4, 13)


def check_week(db, error_code=None):
    rows = []
    requests_by_day = []

    with requests_mock.Mocker(real_http=True) as api:
        if error_code is not None:
            api.get(
                CBR_URL,
                additional_matcher=lambda request: (
                    request.qs.get("date_req") == [test_day.strftime("%d/%m/%Y")]
                ),
                status_code=error_code,
            )

        for day, (attempts, successful, kopecks) in payments.items():
            rate_day, rate, reason = get_rate(db, day, currency)
            rubles = Decimal(kopecks) / 100

            amount_cny = None
            if rate is not None:
                amount_cny = (rubles / rate).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

            rows.append((day, rubles, amount_cny, reason))

        for request in api.request_history:
            requests_by_day.append(request.qs["date_req"][0])

    count = db.execute("SELECT COUNT(*) FROM rates").fetchone()[0]
    print("Дата | Рубли | CNY | Причина пропуска")
    for day, rubles, amount_cny, reason in rows:
        print(day, rubles, amount_cny if amount_cny is not None else "",
              reason, sep=" | ")

    print("Даты запросов:", requests_by_day)
    print("Всего запросов:", len(requests_by_day))
    print("Запросов за 13 апреля:", requests_by_day.count("13/04/2025"))
    print("Записей в SQLite:", count)
    return rows


with TemporaryDirectory() as folder:
    db = open_cache(Path(folder) / "first.sqlite")
    try:
        print("\n1. Пустая база, за 13 апреля приходит 503")
        check_week(db, error_code=503)

        print("\n2. Та же база, ЦБ снова отвечает")
        restored = check_week(db)

        print("\n3. Повтор после восстановления")
        repeated = check_week(db)
        print("Отчеты полностью совпали:", restored == repeated)
    finally:
        db.close()

    db = open_cache(Path(folder) / "second.sqlite")
    try:
        print("\n4. Новая база, за 13 апреля приходит 403")
        check_week(db, error_code=403)
    finally:
        db.close()