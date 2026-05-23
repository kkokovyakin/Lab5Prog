"""
Генератор тестовых данных: транзакции интернет-магазина.
Создаёт CSV и/или бинарный файл.
"""

import csv
import random
import struct

# Бинарный формат: transaction_id(8) user_id(4) product_id(4)
#                  amount(4) price(8) timestamp(8) status(16) category(16)
# Итого: 68 байт
BINARY_FORMAT = "=q i i i d q 16s 16s"
RECORD_SIZE   = struct.calcsize(BINARY_FORMAT)

COLUMNS = [
    "transaction_id", "user_id", "product_id",
    "amount", "price", "timestamp", "status", "category"
]

CATEGORIES = ["Electronics", "Clothing", "Books", "Food",
              "Sports", "Toys", "Home", "Beauty"]
STATUSES   = ["completed", "pending", "cancelled", "refunded"]


def _random_row(tid):
    return {
        "transaction_id": tid,
        "user_id":        random.randint(1, 1_000_000),
        "product_id":     random.randint(1, 50_000),
        "amount":         random.randint(1, 100),
        "price":          round(random.uniform(1.0, 9999.0), 2),
        "timestamp":      random.randint(1_577_836_800, 1_735_689_600),
        "status":         random.choice(STATUSES),
        "category":       random.choice(CATEGORIES),
    }


def pack_record(row):
    """Упаковывает словарь записи в байты."""
    return struct.pack(
        BINARY_FORMAT,
        int(row["transaction_id"]),
        int(row["user_id"]),
        int(row["product_id"]),
        int(row["amount"]),
        float(row["price"]),
        int(row["timestamp"]),
        str(row["status"]).encode()[:16].ljust(16, b"\x00"),
        str(row["category"]).encode()[:16].ljust(16, b"\x00"),
    )


def unpack_record(data):
    """Распаковывает байты в словарь записи."""
    tid, uid, pid, amount, price, ts, status_b, category_b = \
        struct.unpack(BINARY_FORMAT, data)
    return {
        "transaction_id": tid,
        "user_id":        uid,
        "product_id":     pid,
        "amount":         amount,
        "price":          price,
        "timestamp":      ts,
        "status":         status_b.rstrip(b"\x00").decode(),
        "category":       category_b.rstrip(b"\x00").decode(),
    }


def generate_csv(output_file, target_gb, progress_callback=None):
    """Генерирует CSV-файл заданного размера."""
    target_bytes = int(target_gb * 1024 ** 3)
    batch_size   = 50_000
    buf_size     = 8 * 1024 * 1024

    with open(output_file, "w", encoding="utf-8",
              newline="", buffering=buf_size) as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        tid = 1
        while f.tell() < target_bytes:
            writer.writerows(_random_row(tid + i) for i in range(batch_size))
            tid += batch_size
            if progress_callback:
                progress_callback(min(f.tell() / target_bytes * 100, 99))

    if progress_callback:
        progress_callback(100)


def generate_bin(output_file, target_gb, progress_callback=None):
    """Генерирует бинарный файл заданного размера."""
    target_bytes = int(target_gb * 1024 ** 3)
    batch_size   = 50_000
    buf_size     = 8 * 1024 * 1024

    with open(output_file, "wb", buffering=buf_size) as f:
        tid = 1
        while f.tell() < target_bytes:
            batch = bytearray()
            for i in range(batch_size):
                batch += pack_record(_random_row(tid + i))
            f.write(batch)
            tid += batch_size
            if progress_callback:
                progress_callback(min(f.tell() / target_bytes * 100, 99))

    if progress_callback:
        progress_callback(100)