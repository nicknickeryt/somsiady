"""Symulacja płytki Tang Nano 4K: przełączniki -> kNN -> 7-seg i diody.

Mały album (40 przykładów) i krótkie miganie, żeby test trwał sekundy;
odpowiedzi porównywane z modelem knn_argsort dla tego samego albumu.
Każdy test idzie dla obu rdzeni: "narrow" (wariant 0) i "v1" (wariant v1, BEATS = 2).

    py -m pytest test_tn4k.py -v
"""

import sys
from pathlib import Path

import pytest
from myhdl import block, always, instance, delay, StopSimulation, now

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python" / "myhdl_knn"))
from tn4k_hw import knn_tn4k, tn4k_signals, board_data, SEG_FONT, cycles_per_query_core   # noqa: E402
from knn_ref import load_album                                                             # noqa: E402

DATA = board_data(n_album=40, n_queries=8)


CORES = ["narrow", "v1"]


def run(switch_values, core="narrow"):
    """Ustawiaj kolejne wartości przełączników, po każdej zbierz stan wyjść."""
    clk, sw, seg, com, leds, txd, rxd = tn4k_signals()
    seen = []
    wait = 3 * cycles_per_query_core(len(DATA["labels"]), core) + 20

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, txd, rxd, DATA, HEARTBEAT_BIT=4, CORE=core)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            for v in switch_values:
                sw.next = v
                for _ in range(wait):
                    yield clk.negedge
                seen.append((int(seg), int(com), int(leds)))
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    return seen


@pytest.mark.parametrize("core", CORES)
def test_all_queries_match_model(core):
    out = run(list(range(len(DATA["queries"]))), core)
    assert len(out) == len(DATA["queries"])
    for q, (seg, com, leds) in enumerate(out):
        d = DATA["expected"][q]
        assert seg == SEG_FONT[d], f"zapytanie {q}: 7-seg"
        assert leds & 0xF == d, f"zapytanie {q}: D0-D3"
        assert leds >> 7 & 1 == 1, "D7: zgodność z modelem"
        assert leds >> 6 & 1 == int(d == DATA["truth"][q]), "D6: trafione"
        assert leds >> 4 & 1 == 0, "D4: już nie liczy"


@pytest.mark.parametrize("core", CORES)
def test_polarity_switches(core):
    q = 3
    d = DATA["expected"][q]
    (seg, com, _), = run([q | 0x80 | 0x40], core)            # SW7 i SW6 włączone
    assert seg == ~SEG_FONT[d] & 0x7F
    assert com == 1
    (seg, com, _), = run([q], core)
    assert seg == SEG_FONT[d] and com == 0


@pytest.mark.parametrize("core", CORES)
def test_switch_change_mid_computation(core):
    """Przełączenie w trakcie liczenia: po zakończeniu układ liczy nowe zapytanie i pokazuje jego wynik."""
    clk, sw, seg, com, leds, txd, rxd = tn4k_signals()
    n = cycles_per_query_core(len(DATA["labels"]), core)
    seen = []

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, txd, rxd, DATA, HEARTBEAT_BIT=4, CORE=core)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            sw.next = 1
            for _ in range(n // 2 + 30):          # zapytanie 1 jeszcze się liczy
                yield clk.negedge
            sw.next = 5
            for _ in range(3 * n + 40):
                yield clk.negedge
            seen.append(int(leds))
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    leds = seen[0]
    assert leds & 0xF == DATA["expected"][5] and leds >> 7 & 1 == 1


def test_full_board_album_v1():
    """Rdzeń v1 na albumie płytki (512 przykładów): 32 zapytania zgodne z modelem."""
    data = board_data()
    clk, sw, seg, com, leds, txd, rxd = tn4k_signals()
    wait = 3 * cycles_per_query_core(512, "v1") + 20
    seen = []

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, txd, rxd, data, HEARTBEAT_BIT=4, CORE="v1")

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            for q in range(len(data["queries"])):
                sw.next = q
                for _ in range(wait):
                    yield clk.negedge
                seen.append(int(leds))
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    assert [l & 0xF for l in seen] == data["expected"]
    assert all(l >> 7 & 1 for l in seen)


UART_DIV = 8          # w testach: 8 taktów na bit zamiast 234 (BAUD = CLK_HZ / 8)


@pytest.mark.parametrize("core", CORES)
def test_uart_sends_digit(core):
    """Po każdym wyniku na linii TX: '<cyfra>\\r\\n' (8N1), ta sama cyfra co na 7-seg."""
    clk, sw, seg, com, leds, txd, rxd = tn4k_signals()
    n = cycles_per_query_core(len(DATA["labels"]), core)
    queries = [0, 3, 5]
    got = []

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, txd, rxd, DATA, HEARTBEAT_BIT=4, CORE=core,
                       CLK_HZ=8, BAUD=1)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def rx():                          # odbiornik UART w testbenchu: próbkuje środek bitu
            while True:
                yield txd.negedge
                for _ in range(UART_DIV // 2):
                    yield clk.posedge
                assert txd == 0, "bit startu"
                b = 0
                for i in range(8):
                    for _ in range(UART_DIV):
                        yield clk.posedge
                    b |= int(txd) << i
                for _ in range(UART_DIV):
                    yield clk.posedge
                assert txd == 1, "bit stopu"
                got.append(b)

        @instance
        def stim():
            for q in queries:
                sw.next = q
                for _ in range(2 * n + 40 * UART_DIV):
                    yield clk.negedge
            raise StopSimulation

        return dut, clkgen, rx, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    text = bytes(got).decode()
    assert text == "".join(f"{DATA['expected'][q]}\r\n" for q in queries), repr(text)


@pytest.mark.parametrize("core", CORES)
def test_uart_switch_while_sending(core):
    """Zmiana przełączników w trakcie wysyłania: linia dokończona, potem pełna linia z nowym wynikiem."""
    clk, sw, seg, com, leds, txd, rxd = tn4k_signals()
    n = cycles_per_query_core(len(DATA["labels"]), core)
    got = []

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, txd, rxd, DATA, HEARTBEAT_BIT=4, CORE=core,
                       CLK_HZ=1, BAUD=1)       # DIV = 4 (minimum), więc wysyłanie trwa ok. 120 taktów

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def rx():
            while True:
                yield txd.negedge
                for _ in range(2):
                    yield clk.posedge
                b = 0
                for i in range(8):
                    for _ in range(4):
                        yield clk.posedge
                    b |= int(txd) << i
                for _ in range(4):
                    yield clk.posedge
                got.append(b)

        @instance
        def stim():
            sw.next = 1
            while not (leds >> 4 & 1):         # czekaj na start liczenia
                yield clk.negedge
            while leds >> 4 & 1:               # i na wynik
                yield clk.negedge
            for _ in range(20):                # wysyłanie trwa
                yield clk.negedge
            sw.next = 5
            for _ in range(2 * n + 400):
                yield clk.negedge
            raise StopSimulation

        return dut, clkgen, rx, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    text = bytes(got).decode()
    assert text.endswith(f"{DATA['expected'][5]}\r\n"), repr(text)
    lines = text.split("\r\n")
    assert lines[-1] == "" and all(len(l) == 1 for l in lines[:-1]), repr(text)


def uart_send_bytes(clk, rxd, data, div):
    """Generator: nadaje bajty na linię rxd (8N1, div taktów na bit)."""
    for b in data:
        for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
            rxd.next = bit
            for _ in range(div):
                yield clk.negedge


def uart_listener(clk, txd, div, got):
    """Generator: odbiera bajty z linii txd do listy got."""
    while True:
        yield txd.negedge
        for _ in range(div // 2):
            yield clk.posedge
        b = 0
        for i in range(8):
            for _ in range(div):
                yield clk.posedge
            b |= int(txd) << i
        for _ in range(div):
            yield clk.posedge
        got.append(b)


@pytest.mark.parametrize("core", CORES)
def test_uart_query_from_pc(core):
    """Zapytanie z komputera (piksele 0-16): odpowiedź jak model; ramka przerwana 0xFF; wartości > 16."""
    _, X_te, _, _ = load_album()
    clk, sw, seg, com, leds, txd, rxd = tn4k_signals()
    n = cycles_per_query_core(len(DATA["labels"]), core)
    got, leds_after = [], []
    q_a, q_b = 2, 6
    frames = [
        [0xFF] + [int(v) for v in X_te[q_a]],
        [0xFF] + [int(v) for v in X_te[q_b][:20]] + [0xFF] + [int(v) for v in X_te[q_b]],  # resync
    ]
    x_big = [min(int(v) * 2, 40) for v in X_te[q_a]]           # piksele > 16 obcinane do 16
    frames.append([0xFF] + x_big)
    from knn_narrow import quantise4
    from knn_ref import knn_argsort
    X_al, y_al = [], []
    X_tr, _, y_tr, _ = load_album()
    X_al = [quantise4(x) for x in X_tr[:len(DATA["labels"])]]
    exp_big = knn_argsort(X_al, y_tr[:len(DATA["labels"])], quantise4([min(v, 16) for v in x_big]))

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, txd, rxd, DATA, HEARTBEAT_BIT=4, CORE=core,
                       CLK_HZ=8, BAUD=1)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def rx():
            yield from uart_listener(clk, txd, UART_DIV, got)

        @instance
        def stim():
            for _ in range(n + 100):              # wynik zapytania 0 z przycisków
                yield clk.negedge
            for fr in frames:
                yield from uart_send_bytes(clk, rxd, fr, UART_DIV)
                for _ in range(n + 60 * UART_DIV):
                    yield clk.negedge
                leds_after.append((int(leds), int(seg)))
            sw.next = 4                           # przyciski dalej działają
            for _ in range(n + 60 * UART_DIV):
                yield clk.negedge
            leds_after.append((int(leds), int(seg)))
            raise StopSimulation

        return dut, clkgen, rx, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    text = bytes(got).decode()
    want = [DATA["expected"][0], DATA["expected"][q_a], DATA["expected"][q_b], exp_big, DATA["expected"][4]]
    assert text == "".join(f"{d}\r\n" for d in want), repr(text)
    for (l, sg), d in zip(leds_after[:3], want[1:4]):
        assert l & 0xF == d and sg == SEG_FONT[d]
        assert l >> 6 & 3 == 0, "D6, D7 zgaszone dla zapytania z UART"
    l, _ = leds_after[3]
    assert l & 0xF == DATA["expected"][4] and l >> 7 & 1 == 1
