import logging
import sqlite3
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import requests


CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"
CACHE_PATH = Path("data/hw4_rates.sqlite")


def open_cache(path=CACHE_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("""
        CREATE TABLE IF NOT EXISTS rates (
            request_day TEXT NOT NULL,
            currency TEXT NOT NULL,
            rate_day TEXT NOT NULL,
            rate TEXT NOT NULL,
            PRIMARY KEY (request_day, currency)
        )
    """)
    return db


def download_rate(day, currency):
    params = {"date_req": day.strftime("%d/%m/%Y")}

    for attempt in range(1, 4):
        logging.info("%s %s: запрос к ЦБ, попытка %s", day, currency, attempt)

        try:
            response = requests.get(CBR_URL, params=params, timeout=5)
        except (requests.Timeout, requests.ConnectionError) as error:
            reason = type(error).__name__
        else:
            if response.status_code == 200:
                break

            reason = f"HTTP {response.status_code}"
            if response.status_code != 429 and not 500 <= response.status_code < 600:
                raise ValueError(reason)

        logging.warning("%s %s: %s", day, currency, reason)
        if attempt == 3:
            raise ValueError(reason)
        time.sleep(attempt)

    root = ET.fromstring(response.content)
    rate_day = datetime.strptime(root.attrib["Date"], "%d.%m.%Y").date()

    for item in root.findall("Valute"):
        if item.findtext("CharCode") == currency:
            rate = Decimal(item.findtext("VunitRate", "").replace(",", "."))
            if not rate.is_finite() or rate <= 0:
                raise ValueError("Некорректный курс")
            return rate_day, rate

    raise ValueError(f"В ответе ЦБ нет валюты {currency}")


def get_rate(db, day, currency):
    saved = db.execute(
        "SELECT rate_day, rate FROM rates WHERE request_day = ? AND currency = ?",
        (day.isoformat(), currency),
    ).fetchone()

    if saved is not None:
        return saved[0], Decimal(saved[1]), ""

    try:
        rate_day, rate = download_rate(day, currency)
    except (ValueError, KeyError, ArithmeticError, ET.ParseError,
            requests.RequestException) as error:
        reason = str(error)
        logging.warning("%s %s: курс пропущен, %s", day, currency, reason)
        return None, None, reason

    with db:
        db.execute("""
            INSERT INTO rates (request_day, currency, rate_day, rate)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (request_day, currency) DO UPDATE SET
                rate_day = excluded.rate_day,
                rate = excluded.rate
        """, (day.isoformat(), currency, rate_day.isoformat(), str(rate)))

    return rate_day.isoformat(), rate, ""