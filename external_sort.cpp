/*
 * Внешняя сортировка CSV и бинарных файлов (C++).
 * Компилируется как разделяемая библиотека.
 *
 * Сборка (macOS):
 *   g++ -O2 -std=c++17 -shared -fPIC -o sort_lib.dylib external_sort.cpp
 * Сборка (Linux):
 *   g++ -O2 -std=c++17 -shared -fPIC -o sort_lib.so external_sort.cpp
 * Сборка (Windows):
 *   g++ -O2 -std=c++17 -shared -o sort_lib.dll external_sort.cpp
 */

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <queue>
#include <string>
#include <vector>

#ifdef _WIN32
  #include <direct.h>
  #define MKDIR(d) _mkdir(d)
  #define RMDIR(d) _rmdir(d)
  #define EXPORT __declspec(dllexport)
#else
  #include <sys/stat.h>
  #include <unistd.h>
  #define MKDIR(d) mkdir((d), 0755)
  #define RMDIR(d) rmdir(d)
  #define EXPORT __attribute__((visibility("default")))
#endif

// ─── Структура записи (68 байт) ───────────────────────────────────────────────

#pragma pack(push, 1)
struct Record {
    long long transaction_id;
    int       user_id;
    int       product_id;
    int       amount;
    double    price;
    long long timestamp;
    char      status  [16];
    char      category[16];
};
#pragma pack(pop)

static const int RECORD_SIZE = sizeof(Record);

static const char* COLUMNS[] = {
    "transaction_id", "user_id", "product_id", "amount",
    "price", "timestamp", "status", "category"
};
static const int N_COLUMNS = 8;

static const char* CSV_HEADER =
    "transaction_id,user_id,product_id,amount,price,timestamp,status,category";

// ─── Параметры сортировки ─────────────────────────────────────────────────────

static int  g_key_idx = 4;
static bool g_is_bin  = true;

// ─── Утилиты ─────────────────────────────────────────────────────────────────

static double now_sec() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

static long long get_file_size(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    long long sz = ftell(f);
    fclose(f);
    return sz;
}

static void strip_newline(char* s) {
    int n = (int)strlen(s) - 1;
    while (n >= 0 && (s[n] == '\n' || s[n] == '\r'))
        s[n--] = '\0';
}

static int field_index(const char* name) {
    for (int i = 0; i < N_COLUMNS; i++)
        if (strcmp(COLUMNS[i], name) == 0) return i;
    return 4;
}

// ─── Сравнение записей ────────────────────────────────────────────────────────

static bool less_than(const Record& a, const Record& b) {
    switch (g_key_idx) {
        case 0: return a.transaction_id < b.transaction_id;
        case 1: return a.user_id        < b.user_id;
        case 2: return a.product_id     < b.product_id;
        case 3: return a.amount         < b.amount;
        case 4: return a.price          < b.price;
        case 5: return a.timestamp      < b.timestamp;
        case 6: return strncmp(a.status,   b.status,   16) < 0;
        case 7: return strncmp(a.category, b.category, 16) < 0;
    }
    return false;
}

// ─── Разбор CSV-строки ────────────────────────────────────────────────────────

static bool csv_parse(const char* line, Record& r, char* raw_out) {
    strncpy(raw_out, line, 511);
    raw_out[511] = '\0';
    strip_newline(raw_out);

    char status_buf[32]   = {};
    char category_buf[32] = {};
    int n = sscanf(line,
        "%lld,%d,%d,%d,%lf,%lld,%31[^,\n],%31[^,\n\r]",
        &r.transaction_id, &r.user_id, &r.product_id,
        &r.amount, &r.price, &r.timestamp,
        status_buf, category_buf);

    if (n != 8) return false;
    strncpy(r.status,   status_buf,   15); r.status  [15] = '\0';
    strncpy(r.category, category_buf, 15); r.category[15] = '\0';
    return true;
}

// ─── Элемент min-heap ─────────────────────────────────────────────────────────

struct HeapItem {
    Record rec;
    int    src;
    char   raw[512];

    bool operator>(const HeapItem& o) const {
        return less_than(o.rec, rec);
    }
};

// ─── Шаг 1: Разбиение ─────────────────────────────────────────────────────────

static std::vector<std::string>
split_phase(const char* input_file, const char* temp_dir, size_t mem_limit)
{
    size_t chunk_cap = std::max((size_t)5000, mem_limit / sizeof(Record));
    MKDIR(temp_dir);

    FILE* fin = fopen(input_file, g_is_bin ? "rb" : "r");
    if (!fin) return {};
    setvbuf(fin, nullptr, _IOFBF, 1 << 20);

    if (!g_is_bin) {
        char header_buf[512];
        fgets(header_buf, sizeof(header_buf), fin);
    }

    std::vector<std::string> chunks;
    std::vector<Record>      buffer;
    std::vector<std::string> raw_lines;
    buffer.reserve(chunk_cap);

    auto flush = [&]() {
        if (buffer.empty()) return;

        std::vector<int> idx(buffer.size());
        for (int i = 0; i < (int)idx.size(); i++) idx[i] = i;
        std::sort(idx.begin(), idx.end(),
                  [&](int a, int b){ return less_than(buffer[a], buffer[b]); });

        char path[256];
        snprintf(path, sizeof(path), "%s/chunk_%05d.tmp",
                 temp_dir, (int)chunks.size());

        FILE* fout = fopen(path, g_is_bin ? "wb" : "w");
        setvbuf(fout, nullptr, _IOFBF, 1 << 20);
        for (int i : idx) {
            if (g_is_bin)
                fwrite(&buffer[i], RECORD_SIZE, 1, fout);
            else
                fprintf(fout, "%s\n", raw_lines[i].c_str());
        }
        fclose(fout);
        chunks.push_back(path);
        buffer.clear();
        raw_lines.clear();
    };

    if (g_is_bin) {
        Record r;
        while (fread(&r, RECORD_SIZE, 1, fin) == 1) {
            buffer.push_back(r);
            if (buffer.size() >= chunk_cap) flush();
        }
    } else {
        char line[512], raw[512];
        while (fgets(line, sizeof(line), fin)) {
            Record r;
            if (csv_parse(line, r, raw)) {
                buffer.push_back(r);
                raw_lines.push_back(raw);
            }
            if (buffer.size() >= chunk_cap) flush();
        }
    }
    flush();

    fclose(fin);
    return chunks;
}

// ─── Шаг 2: Слияние ───────────────────────────────────────────────────────────

static long long
merge_phase(const std::vector<std::string>& chunks, const char* output_file)
{
    int K = (int)chunks.size();

    std::vector<FILE*> fps(K);
    for (int i = 0; i < K; i++) {
        fps[i] = fopen(chunks[i].c_str(), g_is_bin ? "rb" : "r");
        setvbuf(fps[i], nullptr, _IOFBF, 256 * 1024);
    }

    FILE* fout = fopen(output_file, g_is_bin ? "wb" : "w");
    setvbuf(fout, nullptr, _IOFBF, 4 << 20);

    if (!g_is_bin)
        fprintf(fout, "%s\n", CSV_HEADER);

    std::priority_queue<HeapItem,
                        std::vector<HeapItem>,
                        std::greater<HeapItem>> pq;

    char line[512];
    for (int i = 0; i < K; i++) {
        HeapItem item; item.src = i;
        bool ok = false;
        if (g_is_bin)
            ok = (fread(&item.rec, RECORD_SIZE, 1, fps[i]) == 1);
        else if (fgets(line, sizeof(line), fps[i]))
            ok = csv_parse(line, item.rec, item.raw);
        if (ok) pq.push(item);
    }

    long long written = 0;
    while (!pq.empty()) {
        HeapItem item = pq.top(); pq.pop();
        if (g_is_bin)
            fwrite(&item.rec, RECORD_SIZE, 1, fout);
        else
            fprintf(fout, "%s\n", item.raw);
        ++written;

        HeapItem next; next.src = item.src;
        bool ok = false;
        if (g_is_bin)
            ok = (fread(&next.rec, RECORD_SIZE, 1, fps[item.src]) == 1);
        else if (fgets(line, sizeof(line), fps[item.src]))
            ok = csv_parse(line, next.rec, next.raw);
        if (ok) pq.push(next);
    }

    fclose(fout);
    for (auto fp : fps) if (fp) fclose(fp);
    return written;
}

// ─── Очистка ─────────────────────────────────────────────────────────────────

static void cleanup(const std::vector<std::string>& chunks,
                    const char* temp_dir)
{
    for (const auto& f : chunks) remove(f.c_str());
    RMDIR(temp_dir);
}

// ─── Экспортируемая функция ───────────────────────────────────────────────────

extern "C" {

EXPORT void sort_file(
    const char* input_file,
    const char* output_file,
    const char* key_field,
    int         is_bin,
    double*     out_split,
    double*     out_merge)
{
    g_key_idx = field_index(key_field);
    g_is_bin  = (is_bin != 0);

    long long fsize   = get_file_size(input_file);
    size_t    mem_lim = (size_t)std::max(64LL * 1024 * 1024,
                                         (long long)(fsize * 0.10));

    const char* temp_dir = "temp_chunks_cpp";

    double t1  = now_sec();
    auto chunks = split_phase(input_file, temp_dir, mem_lim);
    *out_split  = now_sec() - t1;

    double t2  = now_sec();
    merge_phase(chunks, output_file);
    *out_merge = now_sec() - t2;

    cleanup(chunks, temp_dir);
}

}  // extern "C"