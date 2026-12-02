import time
import random
import psycopg2

conn = psycopg2.connect(
    dbname="postgres",
    user="lubov",
    host="localhost",
    port="5432"
)
conn.autocommit = True
cur = conn.cursor()

print("Симулятор СЦ запущен! Нажмите Ctrl+C для остановки.\n")

try:
    while True:
        target_route = random.choice([101, 102, 103, 104])
        barcode = None if random.random() < 0.08 else f"LM{random.randint(100000, 999999)}"
        weight = None if random.random() < 0.05 else round(random.uniform(0.3, 12.5), 2)
        is_damaged = 1 if random.random() < 0.04 else 0

        cur.execute("""
            INSERT INTO raw.parcels (barcode, weight_kg, target_route_id, is_damaged)
            VALUES (%s, %s, %s, %s) RETURNING parcel_id;
        """, (barcode, weight, target_route, is_damaged))
        parcel_id = cur.fetchone()[0]

        receiver_id = random.choice([1, 2])
        cur.execute("""
            INSERT INTO raw.scan_events (parcel_id, employee_id, event_type)
            VALUES (%s, %s, 'INBOUND');
        """, (parcel_id, receiver_id))
        print(f"[INBOUND] Принята посылка #{parcel_id} (ШК: {barcode or 'NO_READ'}) -> Рейс {target_route}")

        cur.execute("""
            SELECT p.parcel_id, p.target_route_id FROM raw.parcels p
            WHERE NOT EXISTS (
                SELECT 1 FROM raw.scan_events s WHERE s.parcel_id = p.parcel_id AND s.event_type = 'SORTED'
            )
            ORDER BY RANDOM() LIMIT 1;
        """)
        to_sort = cur.fetchone()
        if to_sort:
            s_pid, s_target = to_sort
            sorter_id = None if random.random() < 0.06 else random.choice([3, 4, 5, 8])
            cur.execute("""
                INSERT INTO raw.scan_events (parcel_id, employee_id, event_type)
                VALUES (%s, %s, 'SORTED');
            """, (s_pid, sorter_id))
            print(f"  [SORTED] Посылка #{s_pid} отсортирована (сотрудник ID: {sorter_id or 'СБОЙ ТСД'})")

        cur.execute("""
            SELECT p.parcel_id, p.target_route_id FROM raw.parcels p
            WHERE p.actual_route_id IS NULL
              AND EXISTS (SELECT 1 FROM raw.scan_events s WHERE s.parcel_id = p.parcel_id AND s.event_type = 'SORTED')
            ORDER BY RANDOM() LIMIT 1;
        """)
        to_ship = cur.fetchone()
        if to_ship and random.random() < 0.75:
            o_pid, o_target = to_ship
            if random.random() < 0.10:
                actual_route = random.choice([r for r in [101, 102, 103, 104] if r != o_target])
                missort_tag = "ЗАСЫЛ!"
            else:
                actual_route = o_target
                missort_tag = "OK"

            cur.execute("UPDATE raw.parcels SET actual_route_id = %s WHERE parcel_id = %s;", (actual_route, o_pid))
            loader_id = random.choice([6, 7])
            cur.execute("""
                INSERT INTO raw.scan_events (parcel_id, employee_id, event_type)
                VALUES (%s, %s, 'OUTBOUND');
            """, (o_pid, loader_id))
            print(f"    [OUTBOUND] Посылка #{o_pid} отгружена в рейс {actual_route} ({missort_tag})")

        time.sleep(3)
except KeyboardInterrupt:
    print("\nСимулятор остановлен.")

