"""
Внешняя сортировка CSV и бинарных файлов.

Алгоритм:
  Шаг 1 — Разбиение: читаем блоками, сортируем, пишем временные чанки.
  Шаг 2 — Слияние:   K-путевое слияние чанков через min-heap.
"""

import csv
import ctypes
import heapq
import os
import time

import generator as gen

COLUMNS = gen.COLUMNS

INT_FIELDS   = {"transaction_id", "user_id", "product_id", "amount", "timestamp"}
FLOAT_FIELDS = {"price"}


# ─── C++ библиотека ───────────────────────────────────────────────────────────

def _lib_name():
    """Имя файла C++ библиотеки для текущей платформы."""
    import sys
    if sys.platform == "win32":   return "sort_lib.dll"
    if sys.platform == "darwin":  return "sort_lib.dylib"
    return "sort_lib.so"


def cpp_available():
    """Проверяет, доступна ли скомпилированная C++ библиотека."""
    return os.path.exists(
        os.path.join(os.path.dirname(__file__), _lib_name()))


def _load_cpp():
    """Загружает C++ библиотеку через ctypes."""
    path = os.path.join(os.path.dirname(__file__), _lib_name())
    lib  = ctypes.CDLL(path)
    lib.sort_file.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p,
        ctypes.c_char_p, ctypes.c_int,
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
    ]
    lib.sort_file.restype = None
    return lib


# ─── Функция ключа ────────────────────────────────────────────────────────────

def _make_key_fn(key_field):
    """Возвращает функцию извлечения ключа из словаря записи."""
    if key_field in INT_FIELDS:   return lambda row: int(row[key_field])
    if key_field in FLOAT_FIELDS: return lambda row: float(row[key_field])
    return lambda row: str(row[key_field])


# ─── Чтение строк для просмотра ──────────────────────────────────────────────

def read_rows(filepath, start, count):
    """
    Читает count строк начиная со строки start.
    Возвращает список кортежей значений.
    """
    is_bin = filepath.endswith(".bin")

    if is_bin:
        rows = []
        with open(filepath, "rb") as f:
            f.seek(start * gen.RECORD_SIZE)
            for _ in range(count):
                raw = f.read(gen.RECORD_SIZE)
                if len(raw) < gen.RECORD_SIZE:
                    break
                row = gen.unpack_record(raw)
                rows.append(tuple(str(row[c]) for c in COLUMNS))
        return rows

    else:
        rows = []
        with open(filepath, "r", encoding="utf-8",
                  errors="replace", newline="") as f:
            reader = csv.reader(f)
            for i, row in enumerate(reader):
                if i < start:
                    continue
                if i >= start + count:
                    break
                rows.append(tuple(row))
        return rows


# ─── Сохранение чанка ────────────────────────────────────────────────────────

def _save_chunk(records, path, is_bin):
    """Сортирует список (key, row) и записывает чанк на диск."""
    records.sort(key=lambda x: x[0])
    if is_bin:
        with open(path, "wb", buffering=2 ** 20) as f:
            for _, row in records:
                f.write(gen.pack_record(row))
    else:
        with open(path, "w", encoding="utf-8",
                  newline="", buffering=2 ** 20) as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
            for _, row in records:
                writer.writerow(row)


# ─── Шаг 1: Разбиение ────────────────────────────────────────────────────────

def _split(input_file, temp_dir, key_fn, memory_limit):
    """
    Разбивает файл на отсортированные чанки.
    Возвращает (список путей к чанкам, заголовок CSV или '').
    """
    is_bin = input_file.endswith(".bin")
    os.makedirs(temp_dir, exist_ok=True)

    chunk_capacity = max(10_000, memory_limit // 600)
    chunk_files    = []
    buffer         = []
    header         = ""

    def flush():
        path = os.path.join(temp_dir, f"chunk_{len(chunk_files):05d}.tmp")
        _save_chunk(buffer, path, is_bin)
        chunk_files.append(path)
        buffer.clear()

    if is_bin:
        with open(input_file, "rb") as f:
            while True:
                raw = f.read(gen.RECORD_SIZE)
                if len(raw) < gen.RECORD_SIZE:
                    break
                row = gen.unpack_record(raw)
                buffer.append((key_fn(row), row))
                if len(buffer) >= chunk_capacity:
                    flush()
    else:
        with open(input_file, "r", encoding="utf-8", newline="") as f:
            header = f.readline().strip()
            for row in csv.DictReader(f, fieldnames=COLUMNS):
                buffer.append((key_fn(row), row))
                if len(buffer) >= chunk_capacity:
                    flush()

    if buffer:
        flush()

    return chunk_files, header


# ─── Шаг 2: Слияние ──────────────────────────────────────────────────────────

def _merge(chunk_files, output_file, key_fn, header):
    """K-путевое слияние чанков в output_file."""
    is_bin = output_file.endswith(".bin")

    # Открываем ридеры для каждого чанка
    if is_bin:
        fps = [open(p, "rb") for p in chunk_files]

        def read_next(fp):
            raw = fp.read(gen.RECORD_SIZE)
            return gen.unpack_record(raw) if len(raw) == gen.RECORD_SIZE else None

    else:
        fps = [
            csv.DictReader(
                open(p, "r", encoding="utf-8", newline="", buffering=2 ** 17),
                fieldnames=COLUMNS
            )
            for p in chunk_files
        ]

        def read_next(reader):
            try:    return next(reader)
            except StopIteration: return None

    # Инициализируем min-heap
    counter = 0
    heap    = []
    for i, fp in enumerate(fps):
        row = read_next(fp)
        if row is not None:
            heapq.heappush(heap, (key_fn(row), counter, i, row))
            counter += 1

    # Записываем результат
    if is_bin:
        with open(output_file, "wb", buffering=4 * 2 ** 20) as f:
            while heap:
                _, _, idx, row = heapq.heappop(heap)
                f.write(gen.pack_record(row))
                next_row = read_next(fps[idx])
                if next_row is not None:
                    heapq.heappush(heap, (key_fn(next_row), counter, idx, next_row))
                    counter += 1
    else:
        with open(output_file, "w", encoding="utf-8",
                  newline="", buffering=4 * 2 ** 20) as f:
            f.write(header + "\n")
            writer = csv.DictWriter(f, fieldnames=COLUMNS,
                                    lineterminator="\n", extrasaction="ignore")
            while heap:
                _, _, idx, row = heapq.heappop(heap)
                writer.writerow(row)
                next_row = read_next(fps[idx])
                if next_row is not None:
                    heapq.heappush(heap, (key_fn(next_row), counter, idx, next_row))
                    counter += 1

    # Закрываем файлы чанков
    for fp in fps:
        try:    fp.close()
        except: fp.reader.close()  # type: ignore


def _cleanup(chunk_files, temp_dir):
    for path in chunk_files:
        try:    os.remove(path)
        except: pass
    try:    os.rmdir(temp_dir)
    except: pass


# ─── Главная функция ─────────────────────────────────────────────────────────

def sort_file(input_file, output_file, key_field, engine,
              progress_callback=None):
    """
    Сортирует input_file в output_file по полю key_field.

    engine            - 'python' или 'cpp'
    progress_callback - функция(stage_name, percent)
    Возвращает словарь: engine, split, merge, total.
    """
    if engine == "cpp" and cpp_available():
        return _sort_cpp(input_file, output_file, key_field,
                         input_file.endswith(".bin"), progress_callback)

    key_fn   = _make_key_fn(key_field)
    fsize    = os.path.getsize(input_file)
    mem_lim  = max(64 * 2 ** 20, int(fsize * 0.10))
    temp_dir = "temp_chunks"

    if progress_callback:
        progress_callback("Разбиение...", 0)

    t1 = time.perf_counter()
    chunk_files, header = _split(input_file, temp_dir, key_fn, mem_lim)
    split_time = time.perf_counter() - t1

    if progress_callback:
        progress_callback("Слияние...", 50)

    t2 = time.perf_counter()
    _merge(chunk_files, output_file, key_fn, header)
    merge_time = time.perf_counter() - t2

    _cleanup(chunk_files, temp_dir)

    if progress_callback:
        progress_callback("Завершено", 100)

    return {
        "engine": "Python",
        "split":  split_time,
        "merge":  merge_time,
        "total":  split_time + merge_time,
    }


def _sort_cpp(input_file, output_file, key_field, is_bin, progress_callback):
    """Вызывает C++ библиотеку для сортировки."""
    if progress_callback:
        progress_callback("C++ сортировка...", 0)

    lib     = _load_cpp()
    t_split = ctypes.c_double(0)
    t_merge = ctypes.c_double(0)

    t0 = time.perf_counter()
    lib.sort_file(
        input_file.encode(),
        output_file.encode(),
        key_field.encode(),
        ctypes.c_int(1 if is_bin else 0),
        ctypes.byref(t_split),
        ctypes.byref(t_merge),
    )
    total = time.perf_counter() - t0

    if progress_callback:
        progress_callback("Завершено", 100)

    return {
        "engine": "C++",
        "split":  t_split.value,
        "merge":  t_merge.value,
        "total":  total,
    }


# ─── Проверка сортировки ─────────────────────────────────────────────────────

def verify(filepath, key_field, engine):
    """
    Проверяет порядок записей по key_field.
    Возвращает (True/False, сообщение).
    """
    is_bin   = filepath.endswith(".bin")
    key_fn   = _make_key_fn(key_field)
    prev_key = None
    checked  = 0
    errors   = 0

    try:
        if is_bin:
            with open(filepath, "rb") as f:
                while True:
                    raw = f.read(gen.RECORD_SIZE)
                    if len(raw) < gen.RECORD_SIZE:
                        break
                    row      = gen.unpack_record(raw)
                    curr_key = key_fn(row)
                    if prev_key is not None and curr_key < prev_key:
                        errors += 1
                        if errors >= 5: break
                    prev_key = curr_key
                    checked += 1
        else:
            with open(filepath, "r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    curr_key = key_fn(row)
                    if prev_key is not None and curr_key < prev_key:
                        errors += 1
                        if errors >= 5: break
                    prev_key = curr_key
                    checked += 1

    except Exception as e:
        return False, f"Ошибка чтения: {e}"

    if errors == 0:
        return True,  f"✓ Порядок корректен. Проверено: {checked:,} записей."
    return False, f"✗ Найдено нарушений: {errors}. Проверено: {checked:,} записей."