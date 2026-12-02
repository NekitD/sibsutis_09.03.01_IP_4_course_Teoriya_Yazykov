import re

LAMBDA = "λ"
EPS = "eps"
END = "$"

class MP:
    def __init__(
        self,
        states,
        input_alpha,
        stack_alpha,
        output_alpha,
        start,
        final,
        start_stack
    ):
        self.states = list(states)
        
        self.input_alpha = list(input_alpha)
        self.stack_alpha = list(stack_alpha)
        self.output_alpha = list(output_alpha)

        self.start = start
        self.final = set(final)
        self.start_stack = start_stack

        self.transitions = {}

    def add(self, q, x, top, q2, replacement, output=""):
        key = (q, x, top)
        value = (q2, replacement, output)

        self.transitions[key] = value


    def step(self, state, rest, stack, output):

        if not stack:
            return None

        top = stack[0] #снов режем на голову и хвост стек
        tail = stack[1:]

        if rest:

            token_type, token_value, position = rest[0]
            key = (state, token_type, top)

            if key in self.transitions: #также ищем переход по ключу
                
                q2, replacement, written = self.transitions[key]

                if written == "num": #чиселки на вывод
                    written = token_value + " "

                new_stack = replacement + tail
                new_output = output + written

                rule = (state, token_type, top, q2, replacement, written) #q1, +, Z, q2, верх.стека, вывод

                return (q2, rest[1:], new_stack, new_output, rule) #куда перешли, убтоаем прочит.символ, новые данные перехода


        # if state == "q1" and rest: #эт если лента не пуста но он захочет прыгнуть в (ибо по идее надо символ менять с лямбды на $ какой-то, но его тогда в алфавит впихивать надо...)
        #     return None

        # Если обычного перехода нет, то λ-переход.
        key = (state, LAMBDA, top)

        if key in self.transitions:
            
            q2, replacement, written = self.transitions[key]

            new_stack = replacement + tail
            new_output = output + written

            rule = (state, LAMBDA, top, q2, replacement, written)

            return (q2, rest, new_stack, new_output, rule)

        return None


    @staticmethod
    def rest_string(rest):
        if not rest:
            return END
        return " ".join(token[1] for token in rest)



    @staticmethod
    def fstate(state, rest, stack, output):
        if not rest:
            rest_str = END
        else:
            rest_str = MP.rest_string(rest)

        if not stack:
            stack_str = EPS
        else:
            stack_str = stack

        return f"({state}, {rest_str}, {stack_str}, '{output}')"


    @staticmethod
    def format_rule(rule):

        if rule is None:
            return ""

        q, x, top, q2, replacement, written = rule
        replacement_str = replacement if replacement else EPS
        return (
            f"δ({q}, {x}, {top}) -> "
            f"({q2}, {replacement_str}, '{written}')"
        )
        

    def ret_reason(self, state, rest, stack):

        if not stack and rest:
            return (
                "магазин пуст (eps), "
                "но входная цепочка содержит символы"
            )

        if not rest and stack and state not in ("q7", "qf"):
            return (
                "входная цепочка прочитана до конца, "
                f"но отсутствует переход '{stack[0]}'"
            )

        if rest:
            x = rest[0][0]
        else:
            x = LAMBDA

        if stack:
            top = stack[0]
        else:
            top = EPS

        return f"нет перехода δ({state}, {x}, {top})"

    def run_process(self, word):

        try:
            tokens = tokenize(word)
        except ValueError as error:
            return False, str(error), "", []

        state = self.start
        rest = tokens
        stack = self.start_stack
        output = ""
        trace = [(state, rest, stack, output, None)]

        while True: #идем как в прошлой лабе 


            if (state in self.final and not rest and not stack):
                return True, "все готово", output, trace


            nxt = self.step(state, rest, stack, output) #1 шаг

            if nxt is None:
                return (False, self.ret_reason(state, rest, stack), output, trace)

            state, rest, stack, output, rule = nxt

            trace.append((state, rest, stack, output, rule))



def tokenize(text):
    
    tokens = []
    pattern = r"\d+|[+\-*/()]"

    i = 0

    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        
        match = re.match(pattern, text[i:])
        if not match:
            raise ValueError(
                f"Недопустимый символ '{text[i]}' "
            )

        value = match.group()
        position = i + 1

        if value.isdigit():
            kind = "num"
        else:
            kind = value

        tokens.append((kind, value, position))
        i += len(value)

    return tokens


def build():
    mp = MP(
        states=["q0", "q1", "q2", "q3", "q4", "q5", "q6", "q7", "qf"],
        input_alpha=["num", "+", "-", "*", "/", "(", ")"],
        stack_alpha=["Z", "+", "-", "*", "/", "n", "("],
        output_alpha=["num", "+", "-", "*", "/", "neg", " "],
        start="q0",
        final=["qf"],
        start_stack="Z"
    )


    for top in mp.stack_alpha:
        mp.add("q0", "num", top, "q1", top, "num")
        mp.add("q0", "(", top, "q0", "(" + top)
        mp.add("q0", "-", top, "q0", "n" + top)


    operator_states = {"*": "q2", "/": "q3", "+": "q4", "-": "q5"}

    for top in mp.stack_alpha:
        for operator, state in operator_states.items():
            mp.add("q1", operator, top, state, top)

        mp.add("q1", ")", top, "q6", top)
        mp.add("q1", LAMBDA, top, "q7", top)

    operator_rules = {
        "q2": {
            "operator": "*",
            "reduce": ["*", "/", "n"]
        },
        "q3": {
            "operator": "/",
            "reduce": ["*", "/", "n"]
        },
        "q4": {
            "operator": "+",
            "reduce": ["+", "-", "*", "/", "n"]
        },
        "q5": {
            "operator": "-",
            "reduce": ["+", "-", "*", "/", "n"]
        }
    }

    output_symbol = {
        "n": "neg"
    }

    for state, rule in operator_rules.items():
        operator = rule["operator"]
        reduce_symbols = rule["reduce"]

        for top in reduce_symbols:
            result = output_symbol.get(top, top) + " " #сброс стека
            mp.add(state, LAMBDA, top, state, "", result)

        for top in mp.stack_alpha:
            if top not in reduce_symbols: # помещение и возврат
                mp.add(state, LAMBDA, top, "q0", operator + top)


    for top in ["+", "-", "*", "/", "n"]: #сброс всего до скобки
        result = output_symbol.get(top, top) + " "
        mp.add("q6", LAMBDA, top, "q6", "", result)

    mp.add("q6", LAMBDA, "(", "q1", "") #возврат к ожиданию операнда


    for top in ["+", "-", "*", "/", "n"]:  #сброс всего до Z(входная уже пустая)
        result = output_symbol.get(top, top) + " "
        mp.add("q7", LAMBDA, top, "q7", "", result)

    mp.add("q7", LAMBDA, "Z", "qf", "") #финал

    return mp

def print_machine(m):

    print("\nМП-ПРЕОБРАЗОВАТЕЛЬ:")

    print(f"Q = {{{', '.join(m.states)}}}")
    print(f"V = {{{', '.join(m.input_alpha)}}}")
    print(f"Z_alph = {{{', '.join(m.stack_alpha)}}}")
    print(f"V' = {{{', '.join(m.output_alpha)}}}")
    print(f"δ")
    print(f"q0 = {m.start}")
    print(f"z0 = {m.start_stack}")
    print(f"F = {{{', '.join(m.final)}}}")


    print(f"Количество переходов: {len(m.transitions)}")
    print("\nПереходы:")

    for (q, x, top), (q2, replacement, written) in m.transitions.items():
        replacement_str = replacement if replacement else EPS

        print(f"δ({q}, {x}, {top}) -> "
            f"({q2}, {replacement_str}, '{written}')"
        )


def translate(m, text):
    
    print("\n" + "-" * 65)
    print(f"Входная строка: {text!r}")

    ok, reason, result, trace = m.run_process(text)

    print("Идем по переходам:\n")

    for i, (state, rest, stack, output, rule) in enumerate(trace):

        if i == 0:
            prefix = "Начальное:"
        else:
            prefix = f"Шаг {i}:"

        print(prefix)

        if rule is not None:
            print(f"[{m.format_rule(rule)}]")

        print(m.fstate(state, rest, stack, output))
        print()

    if ok:
        print("Преобразование успешно выполнено.")
        print(f"ОПЗ: {result}")
    else:
        print("Преобразование упало")
        print(f"Причина: {reason}")

    return ok, reason, result

def main():

    m = build()
    print_machine(m)

    print("\n")

    print("Введите арифметическое выражение.")

    try:
        text = input("> ")
    except EOFError:
        text = ""

    if text.strip():
        translate(m, text)
        return

if __name__ == "__main__":
    main()
