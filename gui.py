
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import external_sort as es
import generator


class App:
    def __init__(self, root):
        self.root = root
        root.title("Внешняя сортировка — Python / C++")
        root.geometry("860x620")

        # ── Переменные формы ─────────────────────────────────────────────────
        self.input_var  = tk.StringVar(value="data.bin")
        self.output_var = tk.StringVar(value="sorted.bin")
        self.key_var    = tk.StringVar(value="price")
        self.engine_var = tk.StringVar(value="python")
        self.size_var   = tk.DoubleVar(value=1.0)
        self.fmt_var    = tk.StringVar(value="both")

        self._build()

    # =========================================================================
    # Построение интерфейса
    # =========================================================================

    def _build(self):
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=5, pady=5)

        for title, builder in [
            ("Генерация",  self._gen_tab),
            ("Сортировка", self._sort_tab),
            ("Просмотр",   self._view_tab),
        ]:
            frame = ttk.Frame(nb)
            nb.add(frame, text=f"  {title}  ")
            builder(frame)

        # Строка состояния
        self.status = tk.StringVar(value="Готов")
        ttk.Label(self.root, textvariable=self.status,
                  relief="sunken", anchor="w").pack(fill="x", padx=5, pady=2)

    # =========================================================================
    # Вкладка: Генерация
    # =========================================================================

    def _gen_tab(self, f):
        ttk.Label(f, text="Генерация данных",
                  font=("Arial", 13, "bold")).pack(pady=10)

        r1 = ttk.Frame(f)
        r1.pack(fill="x", padx=30, pady=4)
        ttk.Label(r1, text="Имя (без расш.):", width=16).pack(side="left")
        self.gen_name = tk.StringVar(value="data")
        ttk.Entry(r1, textvariable=self.gen_name, width=20).pack(side="left")

        r2 = ttk.Frame(f)
        r2.pack(fill="x", padx=30, pady=4)
        ttk.Label(r2, text="Размер (ГБ):", width=16).pack(side="left")
        ttk.Spinbox(r2, from_=0.1, to=10, increment=0.1,
                    textvariable=self.size_var, width=8).pack(side="left")

        r3 = ttk.Frame(f)
        r3.pack(fill="x", padx=30, pady=4)
        ttk.Label(r3, text="Формат:", width=16).pack(side="left")
        for txt, val in [("CSV", "csv"), ("BIN", "bin"), ("Оба", "both")]:
            ttk.Radiobutton(r3, text=txt, variable=self.fmt_var,
                            value=val).pack(side="left", padx=8)

        # Информация
        info = ttk.LabelFrame(f, text="Информация", padding=8)
        info.pack(fill="x", padx=30, pady=8)

        cpp_status = "✓ Доступна" if es.cpp_available() \
                     else "✗ Недоступна (нет sort_lib)"
        ttk.Label(info, text=(
            f"  Размер BIN записи: {generator.RECORD_SIZE} байт\n"
            f"  C++ библиотека:    {cpp_status}\n"
            f"  Файл библиотеки:   {es._lib_name()}"
        ), justify="left", font=("Courier", 9)).pack(anchor="w")

        self.gen_bar = ttk.Progressbar(f, maximum=100)
        self.gen_bar.pack(fill="x", padx=30, pady=8)

        ttk.Button(f, text="▶  Создать",
                   command=self._generate).pack()

    def _generate(self):
        name = self.gen_name.get()
        size = self.size_var.get()
        fmt  = self.fmt_var.get()

        def run():
            try:
                self.gen_bar["value"] = 0
                self.status.set("Генерация...")

                def prog(pct):
                    self.gen_bar["value"] = pct
                    self.root.update_idletasks()

                if fmt in ("csv", "both"):
                    generator.generate_csv(f"{name}.csv", size, prog)
                    self.gen_bar["value"] = 50 if fmt == "both" else 100

                if fmt in ("bin", "both"):
                    generator.generate_bin(f"{name}.bin", size, prog)
                    self.gen_bar["value"] = 100

                self.status.set("Файлы созданы")
                messagebox.showinfo("Готово", "Файлы созданы!")

            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

        threading.Thread(target=run, daemon=True).start()

    # =========================================================================
    # Вкладка: Сортировка
    # =========================================================================

    def _sort_tab(self, f):
        ttk.Label(f, text="Внешняя сортировка",
                  font=("Arial", 13, "bold")).pack(pady=10)

        r1 = ttk.Frame(f)
        r1.pack(fill="x", padx=30, pady=3)
        ttk.Label(r1, text="Входной файл:", width=14).pack(side="left")
        ttk.Entry(r1, textvariable=self.input_var,
                  width=35).pack(side="left", padx=5)
        ttk.Button(r1, text="...", width=3,
                   command=lambda: self._browse(self.input_var)).pack(side="left")

        r2 = ttk.Frame(f)
        r2.pack(fill="x", padx=30, pady=3)
        ttk.Label(r2, text="Выходной файл:", width=14).pack(side="left")
        ttk.Entry(r2, textvariable=self.output_var,
                  width=35).pack(side="left", padx=5)
        ttk.Button(r2, text="...", width=3,
                   command=lambda: self._browse_save(
                       self.output_var)).pack(side="left")

        r3 = ttk.Frame(f)
        r3.pack(fill="x", padx=30, pady=3)
        ttk.Label(r3, text="Ключ:", width=14).pack(side="left")
        ttk.Combobox(r3, textvariable=self.key_var,
                     values=generator.COLUMNS,
                     state="readonly", width=15).pack(side="left")

        # Выбор движка
        eng = ttk.LabelFrame(f, text="Движок сортировки", padding=8)
        eng.pack(fill="x", padx=30, pady=6)

        cpp_ok = es.cpp_available()
        ttk.Radiobutton(eng, text="Python (встроенный)",
                        variable=self.engine_var,
                        value="python").pack(side="left", padx=15)

        cpp_text = "C++ библиотека" if cpp_ok \
                   else "C++ библиотека (недоступна)"
        ttk.Radiobutton(eng, text=cpp_text,
                        variable=self.engine_var, value="cpp",
                        state="normal" if cpp_ok else "disabled"
                        ).pack(side="left", padx=15)

        if not cpp_ok:
            ttk.Label(eng, text="← скомпилируйте external_sort.cpp",
                      foreground="red").pack(side="left")

        # Прогресс
        self.sort_bar = ttk.Progressbar(f, mode="indeterminate")
        self.sort_bar.pack(fill="x", padx=30, pady=8)

        self.sort_phase = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.sort_phase,
                  foreground="gray").pack()

        # Результаты
        res = ttk.LabelFrame(f, text="Результаты", padding=8)
        res.pack(fill="x", padx=30, pady=5)

        self.t_engine = tk.StringVar(value="Движок:    —")
        self.t_split  = tk.StringVar(value="Разбиение: —")
        self.t_merge  = tk.StringVar(value="Слияние:   —")
        self.t_total  = tk.StringVar(value="Итого:     —")

        for var in (self.t_engine, self.t_split, self.t_merge, self.t_total):
            ttk.Label(res, textvariable=var,
                      font=("Courier", 10)).pack(anchor="w")

        btn_row = ttk.Frame(f)
        btn_row.pack(pady=8)
        ttk.Button(btn_row, text="▶ Сортировать",
                   command=self._sort).pack(side="left", padx=10)
        ttk.Button(btn_row, text="✓ Проверить",
                   command=self._verify).pack(side="left", padx=10)

    def _sort(self):
        inp    = self.input_var.get()
        out    = self.output_var.get()
        key    = self.key_var.get()
        engine = self.engine_var.get()

        if not os.path.exists(inp):
            messagebox.showerror("Ошибка", f"Файл не найден:\n{inp}")
            return

        self.sort_bar.start(10)
        self._reset_results()
        self.status.set(f"Сортировка [{engine.upper()}]...")

        def run():
            try:
                def on_progress(phase, pct):
                    self.sort_phase.set(phase)
                    self.root.update_idletasks()

                result = es.sort_file(inp, out, key, engine, on_progress)

                self.t_engine.set(f"Движок:    {result['engine']}")
                self.t_split.set( f"Разбиение: {result['split']:.2f} сек")
                self.t_merge.set( f"Слияние:   {result['merge']:.2f} сек")
                self.t_total.set( f"Итого:     {result['total']:.2f} сек")
                self.sort_phase.set("Завершено")
                self.status.set(
                    f"[{result['engine']}] Готово за "
                    f"{result['total']:.2f} сек")

                messagebox.showinfo("Готово",
                    f"Движок:    {result['engine']}\n"
                    f"Разбиение: {result['split']:.2f} сек\n"
                    f"Слияние:   {result['merge']:.2f} сек\n"
                    f"Итого:     {result['total']:.2f} сек")

            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
                self.status.set("Ошибка")
            finally:
                self.sort_bar.stop()

        threading.Thread(target=run, daemon=True).start()

    def _verify(self):
        out    = self.output_var.get()
        key    = self.key_var.get()
        engine = self.engine_var.get()

        if not os.path.exists(out):
            messagebox.showerror("Ошибка", f"Файл не найден:\n{out}")
            return

        self.status.set(f"Проверка [{engine.upper()}]...")

        def run():
            ok, msg = es.verify(out, key, engine)
            messagebox.showinfo("✓ Проверка пройдена" if ok
                                else "✗ Ошибка сортировки", msg)
            self.status.set(msg)

        threading.Thread(target=run, daemon=True).start()

    def _reset_results(self):
        self.t_engine.set("Движок:    —")
        self.t_split.set( "Разбиение: —")
        self.t_merge.set( "Слияние:   —")
        self.t_total.set( "Итого:     —")
        self.sort_phase.set("")

    # =========================================================================
    # Вкладка: Просмотр
    # =========================================================================

    def _view_tab(self, f):
        ttk.Label(f, text="Просмотр файла",
                  font=("Arial", 13, "bold")).pack(pady=10)

        top = ttk.Frame(f)
        top.pack(fill="x", padx=20, pady=3)
        self.view_var = tk.StringVar(value="sorted.bin")
        ttk.Entry(top, textvariable=self.view_var,
                  width=38).pack(side="left", padx=5)
        ttk.Button(top, text="...", width=3,
                   command=lambda: self._browse(self.view_var)).pack(side="left")

        # Быстрые кнопки
        qf = ttk.Frame(f)
        qf.pack(fill="x", padx=20, pady=2)
        ttk.Label(qf, text="Быстро:").pack(side="left")
        for name in ["data.csv", "data.bin", "sorted.csv", "sorted.bin"]:
            ttk.Button(qf, text=name, width=12,
                       command=lambda n=name: self.view_var.set(n)
                       ).pack(side="left", padx=2)

        # Навигация
        nav = ttk.Frame(f)
        nav.pack(fill="x", padx=20, pady=5)
        self.view_start = tk.IntVar(value=0)
        self.view_count = tk.IntVar(value=20)

        ttk.Label(nav, text="Строка:").pack(side="left")
        ttk.Spinbox(nav, from_=0, to=99_999_999,
                    textvariable=self.view_start,
                    width=10).pack(side="left", padx=3)
        ttk.Label(nav, text="Кол-во:").pack(side="left", padx=(10, 0))
        ttk.Spinbox(nav, from_=1, to=200,
                    textvariable=self.view_count,
                    width=6).pack(side="left", padx=3)
        ttk.Button(nav, text="Показать",
                   command=self._show).pack(side="left", padx=5)
        ttk.Button(nav, text="◀",
                   command=self._prev).pack(side="left", padx=2)
        ttk.Button(nav, text="▶",
                   command=self._next).pack(side="left", padx=2)

        self.file_info = tk.StringVar()
        ttk.Label(f, textvariable=self.file_info,
                  foreground="gray").pack(anchor="w", padx=20)

        # Таблица
        tf = ttk.Frame(f)
        tf.pack(fill="both", expand=True, padx=20, pady=5)

        self.tree = ttk.Treeview(tf, columns=generator.COLUMNS,
                                  show="headings", height=13)
        col_widths = [60, 90, 100, 70, 90, 100, 90, 100]
        for col, w in zip(generator.COLUMNS, col_widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=w, anchor="center")

        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _show(self):
        path  = self.view_var.get()
        start = self.view_start.get()
        count = self.view_count.get()

        if not os.path.exists(path):
            messagebox.showerror("Ошибка", f"Файл не найден:\n{path}")
            return

        size   = os.path.getsize(path)
        is_bin = path.endswith(".bin")

        if is_bin:
            n_rec = size // generator.RECORD_SIZE
            self.file_info.set(
                f"BIN | {size / 1024**3:.2f} ГБ | {n_rec:,} записей")
        else:
            self.file_info.set(f"CSV | {size / 1024**3:.2f} ГБ")

        rows = es.read_rows(path, start, count)

        # Для CSV пропускаем заголовок если он попал в выборку
        if not is_bin and rows and list(rows[0]) == generator.COLUMNS:
            rows = rows[1:]

        for item in self.tree.get_children():
            self.tree.delete(item)

        for i, row in enumerate(rows):
            tag = "even" if i % 2 == 0 else "odd"
            self.tree.insert("", "end", values=row, tags=(tag,))

        self.tree.tag_configure("even", background="#2a2a2a")
        self.tree.tag_configure("odd",  background="#2a2a2a")

        self.status.set(
            f"Строки {start}–{start + len(rows) - 1} | "
            f"{os.path.basename(path)}")

    def _prev(self):
        self.view_start.set(
            max(0, self.view_start.get() - self.view_count.get()))
        self._show()

    def _next(self):
        self.view_start.set(self.view_start.get() + self.view_count.get())
        self._show()

    # =========================================================================
    # Диалоги выбора файла
    # =========================================================================

    def _browse(self, var):
        path = filedialog.askopenfilename(
            filetypes=[("CSV/BIN", "*.csv *.bin"), ("All", "*.*")])
        if path:
            var.set(path)

    def _browse_save(self, var):
        path = filedialog.asksaveasfilename(
            filetypes=[("BIN", "*.bin"), ("CSV", "*.csv"), ("All", "*.*")])
        if path:
            var.set(path)


# ─── Запуск ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()