import random
import graphviz


LAMBDA = "λ"
EPS = "eps"
INF = 10 ** 9


class GrammarError(Exception):
    """Ошибка во входных данных (показывается пользователю в UI)."""


def is_not_term(c):
    return "A" <= c <= "Z"


# ====================================================================
#                              ГРАММАТИКА
# ====================================================================
class Grammar:
    def __init__(self, rules, start):
        self.rules = rules          # {'S': ['0A', '']}  ('' = λ)
        self.start = start
        self.nonterminals = list(rules)
        self.terminals = sorted({c for alts in rules.values()
                                 for a in alts for c in a if not is_not_term(c)})
        self.kind = self.classify()

    def classify(self):
        right = left = False
        for A, alts in self.rules.items():
            for a in alts:
                pos = [i for i, c in enumerate(a) if is_not_term(c)]
                if len(pos) > 1:
                    raise GrammarError(
                        f"Правило {A} -> {a}: больше одного нетерминала. Грамматика не "
                        f"линейная, значит язык не регулярный, и эквивалентный "
                        f"ДКА построить нельзя.")
                if pos and len(a) > 1:
                    if pos[0] == len(a) - 1:
                        right = True
                    elif pos[0] == 0:
                        left = True
                    else:
                        raise GrammarError(
                            f"Правило {A} -> {a}: нетерминал стоит в середине цепочки. "
                            f"Допустимы только формы A -> wB и A -> Bw.")
        if right and left:
            raise GrammarError("В грамматике есть и праволинейные (A -> wB), и леволинейные "
                               "(A -> Bw) правила. Такая грамматика не обязана быть регулярной.")
        return "left" if left else "right"

    def kind_text(self):
        return "праволинейная" if self.kind == "right" else "леволинейная"

    def format_rules(self):
        out = []
        for A, alts in self.rules.items():
            out.append(f"{A} -> " + " | ".join(a if a else LAMBDA for a in alts))
        return "\n".join(out)


def parse_grammar(text):
    rules = {}
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        sep = "->" if "->" in line else ("→" if "→" in line else None)
        if sep is None:
            raise GrammarError(f"Строка {no}: нет знака '->'. Ожидается правило вида  A -> 0B | 1")
        lhs, rhs = line.split(sep, 1)
        lhs = lhs.strip()
        if len(lhs) != 1 or not is_not_term(lhs):
            raise GrammarError(f"Строка {no}: левая часть {lhs!r} должна быть одним нетерминалом "
                               f"(заглавная латинская буква).")
        if not rhs.strip():
            raise GrammarError(f"Строка {no}: пустая правая часть. Для пустой цепочки пишите λ или eps.")
        for alt in rhs.split("|"):
            alt = "".join(alt.split())
            if alt == "":
                raise GrammarError(f"Строка {no}: пустая альтернатива. Для пустой цепочки пишите λ или eps.")
            if alt in (LAMBDA, EPS):
                alt = ""
            elif LAMBDA in alt:
                raise GrammarError(f"Строка {no}: λ нельзя смешивать с другими символами ({alt!r}).")
            lst = rules.setdefault(lhs, [])
            if alt not in lst:
                lst.append(alt)
    if not rules:
        raise GrammarError("Грамматика пуста. Введите хотя бы одно правило.")
    for A, alts in rules.items():
        for a in alts:
            for c in a:
                if is_not_term(c) and c not in rules:
                    raise GrammarError(f"В правиле {A} -> {a} используется нетерминал {c}, "
                                       f"для которого нет ни одного правила.")
    return Grammar(rules, next(iter(rules)))


# ====================================================================
#                                НКА
# ====================================================================
class NKA:
    def __init__(self, states, alphabet, trans, eps, start, finals):
        self.states = states
        self.alphabet = alphabet
        self.trans = trans # (q, a) -> set
        self.eps = eps # q -> set
        self.start = start
        self.finals = finals

    def closure(self, qs):
        res = set(qs)
        stack = list(qs)
        while stack:
            q = stack.pop()
            for r in self.eps.get(q, ()):
                if r not in res:
                    res.add(r)
                    stack.append(r)
        return res

# Приведение к автоматному виду (цепочка длины n -> n-1 новых состояний) + построение НКА.
def build_nka(g):
    states = list(g.nonterminals)
    trans, eps, finals = {}, {}, set()
    counter = [0]

    def new_state(name=None):
        if name is None:
            counter[0] += 1
            name = f"x{counter[0]}"
        if name not in states:
            states.append(name)
        return name

    def edge(src, word, dst):
        if word == "":
            eps.setdefault(src, set()).add(dst)
            return
        cur = src
        for i, ch in enumerate(word):
            nxt = dst if i == len(word) - 1 else new_state()
            trans.setdefault((cur, ch), set()).add(nxt)
            cur = nxt

    if g.kind == "right":
        start = g.start
        for A, alts in g.rules.items():
            for a in alts:
                nts = [c for c in a if is_not_term(c)]
                if nts:
                    edge(A, a[:-1], a[-1])
                elif a == "":
                    finals.add(A)
                else:
                    edge(A, a, new_state("qf"))
                    finals.add("qf")
    else:  # леволинейная: A -> Bw: из B по w в A;  A -> w: из q0 по w в A; финал - S
        start = new_state("q0")
        finals.add(g.start)
        for A, alts in g.rules.items():
            for a in alts:
                nts = [c for c in a if is_not_term(c)]
                if nts:
                    edge(a[0], a[1:], A)
                elif a == "":
                    edge(start, "", A)
                else:
                    edge(start, a, A)
    return NKA(states, list(g.terminals), trans, eps, start, finals)


# ====================================================================
#                                ДКА
# ====================================================================
class DKA:
    def __init__(self, states, alphabet, delta, start, finals, content):
        self.states = states
        self.alphabet = alphabet
        self.delta = delta # (name, a) -> name
        self.start = start
        self.finals = finals
        self.content = content # name -> отсортированный список состояний НКА

    # Возвращает (принята?, шаги, причина). шаг = (из, символ, в).
    def run(self, word):
        state = self.start
        steps = []
        for i, ch in enumerate(word):
            if ch not in self.alphabet:
                return False, steps, (f"символ {ch!r} (позиция {i + 1}) не входит в алфавит "
                                      f"{{{', '.join(self.alphabet)}}}")
            nxt = self.delta.get((state, ch))
            if nxt is None:
                return False, steps, f"нет перехода из {state} по символу {ch!r}"
            steps.append((state, ch, nxt))
            state = nxt
        if state in self.finals:
            return True, steps, ""
        return False, steps, f"цепочка прочитана, но состояние {state} не является конечным"


def nka_to_dka(nka):
    start_set = frozenset(nka.closure({nka.start}))
    names = {start_set: "S0"}
    order = [start_set]
    queue = [start_set]
    delta = {}
    while queue:
        cur = queue.pop(0)
        for a in nka.alphabet:
            move = set()
            for q in cur:
                move |= nka.trans.get((q, a), set())
            if not move:
                continue
            nxt = frozenset(nka.closure(move))
            if nxt not in names:
                names[nxt] = f"S{len(names)}"
                order.append(nxt)
                queue.append(nxt)
            delta[(names[cur], a)] = names[nxt]
    finals = [names[s] for s in order if s & nka.finals]
    content = {names[s]: sorted(s) for s in order}
    return DKA([names[s] for s in order], list(nka.alphabet), delta, names[start_set], finals, content)


# ====================================================================
#                    ГЕНЕРАЦИЯ ЦЕПОЧЕК ПО ГРАММАТИКЕ
# ====================================================================
def min_lengths(g):
    ml = {A: INF for A in g.rules}
    changed = True
    while changed:
        changed = False
        for A, alts in g.rules.items():
            for a in alts:
                total = sum(1 for c in a if not is_not_term(c)) + sum(ml[c] for c in a if is_not_term(c))
                if total < ml[A]:
                    ml[A] = total
                    changed = True
    return ml

# Случайные левосторонние выводы. Возвращает {цепочка: [шаги вывода]}.
def generate_words(g, min_len, max_len, count, seed=None):
    rng = random.Random(seed)
    ml = min_lengths(g)

    def lower_bound(form):
        return sum(1 if not is_not_term(c) else ml[c] for c in form)

    results = {}
    fails = 0
    attempts = 0
    while len(results) < count and attempts < 20000 and fails < 4000:
        attempts += 1
        target = rng.randint(min_len, max_len)
        form = g.start
        steps = [form]
        while len(steps) < 250:
            idx = next((i for i, c in enumerate(form) if is_not_term(c)), None)
            if idx is None:
                break
            cands = [form[:idx] + a + form[idx + 1:] for a in g.rules[form[idx]]]
            good = [f for f in cands if lower_bound(f) <= target] or [f for f in cands if lower_bound(f) <= max_len]
            if not good:
                break
            form = rng.choice(good)
            steps.append(form)
        if not any(is_not_term(c) for c in form) and min_len <= len(form) <= max_len and form not in results:
            results[form] = steps
            fails = 0
        else:
            fails += 1
    return results


# ====================================================================
#                          ТЕКСТОВОЕ ПРЕДСТАВЛЕНИЕ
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
#                              GRAPHVIZ
# ====================================================================
def merge_edges(edges):
    merged = {}
    for s, a, d in edges:
        merged.setdefault((s, d), []).append(a)
    return merged


def nka_graph(nka):
    dot = graphviz.Digraph("NKA", format="png")
    dot.attr(rankdir="LR")
    dot.node("__start", shape="point")
    for st in nka.states:
        dot.node(st, shape="doublecircle" if st in nka.finals else "circle")
    dot.edge("__start", nka.start)
    edges = [(q, a, r) for (q, a), rs in nka.trans.items() for r in rs]
    edges += [(q, LAMBDA, r) for q, rs in nka.eps.items() for r in rs]
    for (s, d), labels in merge_edges(edges).items():
        dot.edge(s, d, label=",".join(sorted(labels)))
    return dot


def dka_graph(dka):
    dot = graphviz.Digraph("DKA", format="png")
    dot.attr(rankdir="LR")
    dot.node("__start", shape="point")
    for st in dka.states:
        dot.node(st, shape="doublecircle" if st in dka.finals else "circle")
    dot.edge("__start", dka.start)
    edges = [(q, a, r) for (q, a), r in dka.delta.items()]
    for (s, d), labels in merge_edges(edges).items():
        dot.edge(s, d, label=",".join(sorted(labels)))
    return dot


def render_png(dot):
    return dot.pipe(format="png")
