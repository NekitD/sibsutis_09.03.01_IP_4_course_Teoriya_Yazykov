import base64
import tkinter as tk
import graphviz
from tkinter import filedialog, messagebox, scrolledtext, ttk
from backend import (LAMBDA, EPS, GrammarError, parse_grammar, build_nka, nka_to_dka, generate_words)

# ====================================================================
#       GUI
# ====================================================================
SAMPLE = """# Нетерминал - заглавная латинская буква, начальный символ - слева в первой строке
# λ или eps - пустая цепочка, альтернативы через |
S -> 001A
A -> 0A | 1A | 11
"""

HELP_TEXT = """ФОРМАТ ВВОДА

Каждое правило - с новой строки:  A -> альтернатива1 | альтернатива2
  * нетерминал - одна заглавная латинская буква (A..Z);
  * всё остальное (цифры, строчные буквы, знаки) - терминалы;
  * начальный символ - левая часть первого правила;
  * пустая цепочка записывается как λ или eps;
  * строки, начинающиеся с #, - комментарии.

Допустимы праволинейные (A -> wB, A -> w) или леволинейные (A -> Bw, A -> w)
грамматики (w - цепочка терминалов, в том числе пустая). Только для таких
грамматик (регулярные языки) эквивалентный ДКА существует.

ПРИМЕР 1 (цепочки из {0,1}, начинающиеся с 001 и заканчивающиеся на 11):
S -> 001A
A -> 0A | 1A | 11

ПРИМЕР 2 (чётное число нулей):
S -> 1S | 0A | λ
A -> 1A | 0S

ПРИМЕР 3 (леволинейная, оканчиваются на 11):
S -> S0 | S1 | A
A -> 11

ПОРЯДОК РАБОТЫ
  Расчёты -> Построить ДКА  (НКА, ДКА, таблица переходов, графы)
  Расчёты -> Сгенерировать и проверить цепочки  (диапазон длин и количество - слева)
  Расчёты -> Проверить введённую цепочку
  Галочка «Показывать процесс» включает подробный вывод вывода и тактов автомата.
  Запись результатов в файл - сохраняет содержимое вкладки «Журнал расчётов».
"""

AUTHOR_TEXT = "Автор: Дорогин Н. С.\nГруппа: ИП-312"
THEME_TEXT = ("Преобразование конструкций, задающих язык.\n\n"
              "По заданной грамматике (регулярной) строится эквивалентный ДКА с функцией\n"
              "переходов в виде таблицы. По грамматике генерируются цепочки заданной длины,\n"
              "которые проверяются построенным автоматом. Возможна проверка своей цепочки.")


# ====================================================================
#       ТЕКСТОВОЕ ПРЕДСТАВЛЕНИЕ
# ====================================================================
def show(s):
    return s if s else LAMBDA


def dka_table_rows(dka):
    header = ["Состояние"] + dka.alphabet + ["Состав (из НКА)", "Метка"]
    rows = []
    for st in dka.states:
        mark = []
        if st == dka.start:
            mark.append("начальное")
        if st in dka.finals:
            mark.append("конечное")
        rows.append([st] + [dka.delta.get((st, a), "–") for a in dka.alphabet] 
                    + ["{" + ", ".join(dka.content[st]) + "}", ", ".join(mark)])
    return header, rows


def format_table(header, rows):
    widths = [max(len(str(r[i])) for r in [header] + rows) for i in range(len(header))]
    line = lambda r: " | ".join(str(c).ljust(w) for c, w in zip(r, widths))
    sep = "-+-".join("-" * w for w in widths)
    return "\n".join([line(header), sep] + [line(r) for r in rows])


def nka_table_text(nka):
    cols = nka.alphabet + ([LAMBDA] if nka.eps else [])
    header = ["Состояние"] + cols + ["Метка"]
    rows = []
    for st in nka.states:
        row = [st]
        for a in nka.alphabet:
            t = sorted(nka.trans.get((st, a), ()))
            row.append("{" + ", ".join(t) + "}" if t else "–")
        if nka.eps:
            t = sorted(nka.eps.get(st, ()))
            row.append("{" + ", ".join(t) + "}" if t else "–")
        mark = []
        if st == nka.start:
            mark.append("начальное")
        if st in nka.finals:
            mark.append("конечное")
        row.append(", ".join(mark))
        rows.append(row)
    return format_table(header, rows)


# ====================================================================
#       GRAPHVIZ
# ====================================================================
def merge_edges(edges):
    merged = {}
    for s, a, d in edges:
        merged.setdefault((s, d), []).append(a)
    return merged


def nka_graph(nka):
    g = graphviz.Digraph("NKA", format="png")
    g.attr(rankdir="LR")
    g.node("__start", shape="point")
    for st in nka.states:
        g.node(st, shape="doublecircle" if st in nka.finals else "circle")
    g.edge("__start", nka.start)
    edges = [(q, a, r) for (q, a), rs in nka.trans.items() for r in rs]
    edges += [(q, LAMBDA, r) for q, rs in nka.eps.items() for r in rs]
    for (s, d), labels in merge_edges(edges).items():
        g.edge(s, d, label=",".join(sorted(labels)))
    return g


def dka_graph(dka):
    g = graphviz.Digraph("DKA", format="png")
    g.attr(rankdir="LR")
    g.node("__start", shape="point")
    for st in dka.states:
        g.node(st, shape="doublecircle" if st in dka.finals else "circle")
    g.edge("__start", dka.start)
    edges = [(q, a, r) for (q, a), r in dka.delta.items()]
    for (s, d), labels in merge_edges(edges).items():
        g.edge(s, d, label=",".join(sorted(labels)))
    return g


def render_png(g):
    return g.pipe(format="png")

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ТЯП. Курсовая (Тема 10). Грамматика -> ДКА.")
        self.geometry("1280x700")
        self.grm = self.nka = self.dka = None
        self.src = None
        self.images = {}
        self.menu()
        self.layout()

    # ---------интерфейс----------------
    def menu(self):
        m = tk.Menu(self)
        m.add_command(label="Автор", command=lambda: messagebox.showinfo("Автор", AUTHOR_TEXT))
        m.add_command(label="Тема", command=lambda: messagebox.showinfo("Тема", THEME_TEXT))
        m.add_command(label="Справка", command=self.show_help)
        m.add_command(label="Запись расчётов в файл", command=self.save_file)
        m.add_command(label="Сохранить граф ДКА (PNG)", command=lambda: self.save_graph("dka"))
        m.add_command(label="Сохранить граф НКА (PNG)", command=lambda: self.save_graph("nka"))
        m.add_command(label="Очистить журнал", command=self.clear_log)
        self.config(menu=m)

    def layout(self):
        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)

        # Поле ввода грамматики
        left = ttk.Frame(pw, padding=6)
        pw.add(left, weight=1)
        ttk.Label(left, text="Грамматика:").pack(anchor="w")
        self.txt_gr = scrolledtext.ScrolledText(left, width=40, height=16, font=("Consolas", 11))
        self.txt_gr.pack(fill="both", expand=True)
        self.txt_gr.insert("1.0", SAMPLE)

        # Параметры для генерации цепочек
        box = ttk.LabelFrame(left, text="Генерация цепочек", padding=6)
        box.pack(fill="x", pady=6)
        self.v_min, self.v_max, self.v_cnt = tk.StringVar(value="3"), tk.StringVar(value="8"), tk.StringVar(value="5")
        for i, (t, v) in enumerate([("Мин. длина", self.v_min), ("Макс. длина", self.v_max), ("Количество", self.v_cnt)]):
            ttk.Label(box, text=t).grid(row=i, column=0, sticky="w")
            ttk.Spinbox(box, from_=0, to=100, textvariable=v, width=6).grid(row=i, column=1, padx=6, pady=1)
        self.v_steps = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Показывать процесс (вывод и такты)", variable=self.v_steps).pack(anchor="w")

        ttk.Button(left, text="Построить ДКА", command=self.on_build).pack(fill="x", pady=2)
        ttk.Button(left, text="Сгенерировать и проверить", command=self.on_generate).pack(fill="x", pady=2)

        # Поле ввода своей цепочки
        ub = ttk.LabelFrame(left, text="Своя цепочка (пусто или λ - пустая)", padding=6)
        ub.pack(fill="x", pady=6)
        self.v_user = tk.StringVar()
        e = ttk.Entry(ub, textvariable=self.v_user)
        e.pack(fill="x")
        e.bind("<Return>", lambda _e: self.on_check_user())
        ttk.Button(ub, text="Проверить", command=self.on_check_user).pack(fill="x", pady=(4, 0))

        self.status = tk.StringVar(value="Готово.")
        ttk.Label(left, textvariable=self.status, foreground="#a00", wraplength=300, justify="left").pack(anchor="w")

        # Вкладка "Журнал расчётов"
        right = ttk.Notebook(pw)
        pw.add(right, weight=3)
        self.log_box = scrolledtext.ScrolledText(right, font=("Consolas", 10), wrap="none")
        right.add(self.log_box, text="Журнал расчётов")

        # Вкладка "Таблица ДКА"
        tab = ttk.Frame(right)
        self.tree = ttk.Treeview(tab, show="headings")
        self.tree.pack(fill="both", expand=True)
        right.add(tab, text="Таблица ДКА")

        # Вкладки "Граф ДКА" и "Граф НКА"
        self.canvases = {}
        for key, title in (("dka", "Граф ДКА"), ("nka", "Граф НКА")):
            fr = ttk.Frame(right)
            cv = tk.Canvas(fr, bg="white")
            sx = ttk.Scrollbar(fr, orient="horizontal", command=cv.xview)
            sy = ttk.Scrollbar(fr, orient="vertical", command=cv.yview)
            cv.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
            sy.pack(side="right", fill="y")
            sx.pack(side="bottom", fill="x")
            cv.pack(fill="both", expand=True)
            right.add(fr, text=title)
            self.canvases[key] = cv

    def show_help(self):
        w = tk.Toplevel(self)
        w.title("Справка")
        t = scrolledtext.ScrolledText(w, width=90, height=34, font=("Consolas", 10))
        t.pack(fill="both", expand=True)
        t.insert("1.0", HELP_TEXT)
        t.config(state="disabled")

    # ---------вспомогательное----------------
    def log(self, text=""):
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")

    def clear_log(self):
        self.log_box.delete("1.0", "end")
        self.status.set("Журнал очищен.")

    def error(self, msg):
        self.status.set("Ошибка: " + msg)
        self.log("ОШИБКА: " + msg)
        messagebox.showerror("Ошибка", msg)

    def gen_int(self, var, name, low, high):
        try:
            v = int(var.get())
        except ValueError:
            raise GrammarError(f"Поле «{name}» должно быть целым числом.")
        if not low <= v <= high:
            raise GrammarError(f"Поле «{name}» должно быть в пределах от {low} до {high}.")
        return v

    def ensure_built(self):
        src = self.txt_gr.get("1.0", "end")
        if self.dka is None or src != self.src:
            self.build(src)

    # ---------ПОСТРОЕНИЕ----------------
    def build(self, src):
        grm = parse_grammar(src)
        nka = build_nka(grm)
        dka = nka_to_dka(nka)
        self.grm, self.nka, self.dka, self.src = grm, nka, dka, src

        self.log("=" * 70)
        self.log("ПОСТРОЕНИЕ ДКА ПО ГРАММАТИКЕ")
        self.log("=" * 70)
        self.log(f"Грамматика ({grm.kind_text()}), начальный символ {grm.start}:")
        self.log(grm.format_rules())
        self.log(f"Терминалы: {{{', '.join(grm.terminals)}}}")
        self.log(f"Нетерминалы: {{{', '.join(grm.nonterminals)}}}")
        if grm.terminals == []:
            self.log("Внимание: в грамматике нет терминалов, язык содержит максимум пустую цепочку.")
        extra = [s for s in nka.states if s not in grm.nonterminals]
        self.log("\nШаг 1. Приведение к автоматному виду и построение НКА.")
        self.log("Каждая цепочка терминалов длины n разбивается добавлением n-1 нового состояния"
                 + (f" (новые состояния: {', '.join(extra)})." if extra else "."))
        self.log(f"Начальное состояние: {nka.start}; конечные: {{{', '.join(sorted(nka.finals))}}}")
        self.log(nka_table_text(nka))

        self.log("\nШаг 2. Построение ДКА (метод подмножеств).")
        for st in dka.states:
            self.log(f"  {st} = {{{', '.join(dka.content[st])}}}")
        header, rows = dka_table_rows(dka)
        self.log("\nТаблица переходов ДКА ('–' - перехода нет):")
        self.log(format_table(header, rows))
        self.log(f"\nНачальное: {dka.start};  конечные: {{{', '.join(dka.finals) or '–'}}}")
        self.log("")

        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = header
        for h in header:
            self.tree.heading(h, text=h)
            self.tree.column(h, width=90 if h not in ("Состав (из НКА)", "Метка") else 170, anchor="center")
        for r in rows:
            self.tree.insert("", "end", values=r)
        self.draw_graphs()
        self.status.set(f"ДКА построен: {len(dka.states)} состояний.")

    def draw_graphs(self):
        for key, builder, obj in (("dka", dka_graph, self.dka), ("nka", nka_graph, self.nka)):
            cv = self.canvases[key]
            cv.delete("all")
            try:
                g = builder(obj)
                png = render_png(g)
                img = tk.PhotoImage(data=base64.b64encode(png))
                self.images[key] = img
                cv.create_image(0, 0, anchor="nw", image=img)
                cv.configure(scrollregion=(0, 0, img.width(), img.height()))
            except Exception as e:  # ExecutableNotFound и прочее
                cv.create_text(20, 20, anchor="nw", text=(
                    "Не удалось нарисовать граф.\nУстановите graphviz (pip) и Graphviz (программа dot в PATH).\n"
                    f"Причина: {e}"))
                self.log(f"Граф ({key}) не нарисован: {e}\nОписание:\n{builder(obj).source}")

    # ---------обработчики----------------
    def on_build(self):
        try:
            self.build(self.txt_gr.get("1.0", "end"))
        except GrammarError as e:
            self.error(str(e))
        except Exception as e:
            self.error(f"Непредвиденная ошибка: {e}")

    def print_check(self, word, how):
        ok, steps, reason = self.dka.run(word)
        self.log(f"Цепочка: {show(word)!r}  ({how})")
        if self.v_steps.get():
            cur = word
            self.log(f"  ({self.dka.start}, {show(cur)})")
            for s, ch, d in steps:
                cur = cur[1:]
                self.log(f"  δ({s}, {ch}) = {d}   ⊢  ({d}, {show(cur)})")
            if not ok and reason:
                self.log(f"  остановка: {reason}")
        self.log("  Результат: " + ("ДОПУЩЕНА" if ok else f"НЕ допущена - {reason}"))
        return ok

    def on_generate(self):
        try:
            self.ensure_built()
            min_len = self.gen_int(self.v_min, "Мин. длина", 0, 100)
            max_len = self.gen_int(self.v_max, "Макс. длина", 0, 100)
            cnt = self.gen_int(self.v_cnt, "Количество", 1, 200)
            if min_len > max_len:
                raise GrammarError("Минимальная длина не может быть больше максимальной.")
            self.log("=" * 70)
            self.log(f"ГЕНЕРАЦИЯ ЦЕПОЧЕК: длина от {min_len} до {max_len}, нужно {cnt}")
            self.log("=" * 70)
            words = generate_words(self.grm, min_len, max_len, cnt)
            if not words:
                raise GrammarError("В заданном диапазоне длин не удалось породить ни одной цепочки.")
            if len(words) < cnt:
                self.log(f"Найдено только {len(words)} из {cnt} (в этом диапазоне язык, возможно, меньше).")
            good = 0
            for w, deriv in sorted(words.items(), key=lambda kv: (len(kv[0]), kv[0])):
                if self.v_steps.get():
                    self.log("Вывод: " + " => ".join(show(s) for s in deriv))
                good += self.print_check(w, "сгенерирована по грамматике")
                self.log("")
            self.log(f"Итого: допущено автоматом {good} из {len(words)} сгенерированных цепочек."
                     + ("" if good == len(words) else "  !!! есть расхождение, проверьте построение"))
            self.status.set(f"Допущено {good} из {len(words)}.")
        except GrammarError as e:
            self.error(str(e))
        except Exception as e:
            self.error(f"Непредвиденная ошибка: {e}")

    def on_check_user(self):
        try:
            self.ensure_built()
            w = self.v_user.get().strip()
            if w in (LAMBDA, EPS):
                w = ""
            self.log("=" * 70)
            self.log("ПРОВЕРКА ВВЕДЁННОЙ ЦЕПОЧКИ")
            self.log("=" * 70)
            ok = self.print_check(w, "введена пользователем")
            self.log("")
            self.status.set("Цепочка допущена." if ok else "Цепочка не допущена.")
        except GrammarError as e:
            self.error(str(e))
        except Exception as e:
            self.error(f"Непредвиденная ошибка: {e}")

    def save_file(self):
        content = self.log_box.get("1.0", "end").strip()
        if not content:
            messagebox.showwarning("Запись", "Журнал пуст: сначала выполните расчёты.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Текстовый файл", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content + "\n")
            self.status.set(f"Сохранено: {path}")
        except OSError as e:
            self.error(f"Не удалось записать файл: {e}")

    def save_graph(self, key):
        if self.dka is None:
            messagebox.showwarning("Сохранение графа", "Сначала постройте автомат (Расчёты → Построить ДКА).")
            return
        builder = dka_graph if key == "dka" else nka_graph
        obj = self.dka if key == "dka" else self.nka
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG-изображение", "*.png")])
        if not path:
            return
        try:
            png = render_png(builder(obj))
            with open(path, "wb") as f:
                f.write(png)
            self.status.set(f"Граф сохранён: {path}")
        except Exception as e:
            self.error(f"Не удалось сохранить граф: {e}")

if __name__ == "__main__":
    App().mainloop()
