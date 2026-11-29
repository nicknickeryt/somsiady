"""Symulacja całej płytki: bajty idą bit po bicie po linii RX, odpowiedź wraca po TX.

Ten sam model co w software/python/myhdl_knn (knn_argsort) daje oczekiwaną cyfrę.
Mały album i szybki UART (8 taktów na bit), żeby symulacja trwała sekundy.

    py -m pytest test_board.py -v
"""

import random
import sys
from pathlib import Path

import pytest
from myhdl import block, always, instance, delay, StopSimulation

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python" / "myhdl_knn"))
from knn_ref import load_album, pack, knn_argsort          # noqa: E402
from board_hw import knn_top, board_signals, SEG_FONT, SYNC  # noqa: E402

DIV = 8                                   # takty na bit UART w symulacji
X_TR, X_TE, Y_TR, Y_TE = load_album()


def run_board(X, y, frames, n_led=6, n_dig=4, **params):
    """Wyślij ramki (listy bajtów) przez RX; zwróć odebrane bajty TX i stan wyjść po każdej."""
    clk, rx, tx, seg, dig, leds = board_signals(n_led, n_dig)
    album = [pack(x) for x in X]
    labels = [int(l) for l in y]
    replies, outputs = [], []

    @block
    def tb():
        dut = knn_top(clk, rx, tx, seg, dig, leds, album, labels,
                      CLK_HZ=DIV, BAUD=1, **params)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        def send_byte(b):
            for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
                rx.next = bit
                for _ in range(DIV):
                    yield clk.negedge

        def recv_byte():
            limit = 20 * (len(album) * 67 + 1000)
            while tx:                                  # czekaj na bit startu
                yield clk.negedge
                limit -= 1
                assert limit > 0, "brak odpowiedzi z TX"
            for _ in range(DIV // 2):                  # środek bitu startu
                yield clk.negedge
            value = 0
            for i in range(8):
                for _ in range(DIV):
                    yield clk.negedge
                value |= int(tx) << i
            for _ in range(DIV):                       # bit stopu
                yield clk.negedge
            assert tx == 1, "zły bit stopu"
            return value

        @instance
        def stim():
            for _ in range(30):                        # reset po włączeniu
                yield clk.negedge
            for frame in frames:
                for b in frame:
                    yield from send_byte(b)
                v = yield from recv_byte()
                replies.append(v)
                for _ in range(4):
                    yield clk.negedge
                outputs.append((int(seg), int(dig), int(leds)))
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    assert len(replies) == len(frames), "pusty wynik nie może przejść"
    return replies, outputs


def frame(q):
    return [SYNC] + [int(v) for v in q]


def small_album(n):
    rng = random.Random(2026)
    idx = sorted(rng.sample(range(len(X_TR)), n))
    return X_TR[idx], Y_TR[idx]


def test_queries_match_model():
    X, y = small_album(30)
    qs = [X_TE[i] for i in range(6)]
    replies, _ = run_board(X, y, [frame(q) for q in qs])
    assert replies == [0x30 + knn_argsort(X, y, q) for q in qs]


def test_resync_after_lost_bytes():
    """Ucięta ramka, potem pełna: 0xFF zaczyna od nowa, odpowiedź dotyczy pełnej ramki."""
    X, y = small_album(20)
    q = X_TE[3]
    broken = [SYNC] + [1, 2, 3]
    replies, _ = run_board(X, y, [broken + frame(q)])
    assert replies == [0x30 + knn_argsort(X, y, q)]


@pytest.mark.parametrize("active_low", [True, False])
def test_display_and_leds(active_low):
    X, y = small_album(20)
    q = X_TE[0]
    d = knn_argsort(X, y, q)
    _, outs = run_board(X, y, [frame(q)], SEG_ACTIVE_LOW=active_low,
                        DIG_ACTIVE_LOW=active_low, LED_ACTIVE_LOW=active_low)
    seg, dig, leds = outs[0]
    inv = (lambda v, n: ~v & (2 ** n - 1)) if active_low else (lambda v, n: v)
    assert inv(seg, 8) == SEG_FONT[d]                 # cyfra na wyświetlaczu
    assert inv(dig, 4) == 0b0001                      # świeci tylko cyfra 0
    assert inv(leds, 6) & 0xF == d                    # cyfra binarnie na diodach
    assert inv(leds, 6) & 0x10 == 0                   # już nie liczy
