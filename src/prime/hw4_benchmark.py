import argparse
import sys
from datetime import timedelta
from statistics import median
from time import perf_counter

from prime.hw4_payments import get_period, get_clickhouse_client
from prime.hw4_payments import load_clickhouse, query_postgres


def peak_mib():
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20

    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2**20 if sys.platform == "darwin" else 2**10)


def measure(connection, query, start, end):
    query(connection, start, end)  # прогрев, в замеры не входит

    times = []
    for _ in range(5):
        before = perf_counter()
        query(connection, start, end)
        elapsed_ms = (perf_counter() - before) * 1000
        times.append(elapsed_ms)

    return times, peak_mib()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", choices=["postgres", "clickhouse"], required=True)
    parser.add_argument("--variant", type=int, required=True)
    args = parser.parse_args()

    start, end, _ = get_period(args.variant)

    if args.db == "postgres":
        from prime.config import get_engine

        with get_engine().connect() as connection:
            times, memory = measure(connection, query_postgres, start, end)
    else:
        client = get_clickhouse_client()
        try:
            times, memory = measure(client, load_clickhouse, start, end)
        finally:
            client.close()

    print("База:", args.db)
    print("Период по UTC:", start, "-", end - timedelta(days=1))
    print("Время повторов, мс:", ", ".join(f"{value:.2f}" for value in times))
    print("Медиана, мс:", f"{median(times):.2f}")
    print("Пик памяти клиента, МиБ:", f"{memory:.2f}")


if __name__ == "__main__":
    main()