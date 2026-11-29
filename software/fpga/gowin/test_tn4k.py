"""Symulacja płytki Tang Nano 4K: przełączniki -> kNN -> 7-seg i diody.

Mały album (40 przykładów) i krótkie miganie, żeby test trwał sekundy;
odpowiedzi porównywane z modelem knn_argsort dla tego samego albumu.
Każdy test idzie dla obu rdzeni: "narrow" (wariant 0) i "v1" (wariant v1, BEATS = 2).

    py -m pytest test_tn4k.py -v
"""

import sys
from pathlib import Path

import pytest
from myhdl import block, always, instance, delay, StopSimulation

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python" / "myhdl_knn"))
from tn4k_hw import knn_tn4k, tn4k_signals, board_data, SEG_FONT, cycles_per_query_core   # noqa: E402

DATA = board_data(n_album=40, n_queries=8)


CORES = ["narrow", "v1"]


def run(switch_values, core="narrow"):
    """Ustawiaj kolejne wartości przełączników, po każdej zbierz stan wyjść."""
    clk, sw, seg, com, leds = tn4k_signals()
    seen = []
    wait = 3 * cycles_per_query_core(len(DATA["labels"]), core) + 20

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, DATA, HEARTBEAT_BIT=4, CORE=core)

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
    clk, sw, seg, com, leds = tn4k_signals()
    n = cycles_per_query_core(len(DATA["labels"]), core)
    seen = []

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, DATA, HEARTBEAT_BIT=4, CORE=core)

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
    clk, sw, seg, com, leds = tn4k_signals()
    wait = 3 * cycles_per_query_core(512, "v1") + 20
    seen = []

    @block
    def tb():
        dut = knn_tn4k(clk, sw, seg, com, leds, data, HEARTBEAT_BIT=4, CORE="v1")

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
