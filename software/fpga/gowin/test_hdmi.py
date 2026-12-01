"""Testy wersji z HDMI (hdmi_hw.py).

    py -m pytest test_hdmi.py -v           # ok. 3-5 min (dwie pełne ramki obrazu w symulacji)
    py test_hdmi.py                        # dodatkowo zapisuje ramkę do hdmi_frame.png (podgląd)

1. koder TMDS = model tmds_ref na losowych danych, dekodowanie daje te same bajty,
   nierównowaga DC ograniczona;
2. ramka 640 x 480: odbiór słów TMDS, dekodowanie, sprawdzenie synchronizacji i treści
   (piksele obrazka zapytania, kolor dużej cyfry, numer zapytania);
3. przyciski S1/S2 na module zmieniają zapytanie, wynik zgodny z modelem (rdzeń wariant 0 i v1).
"""

import random
import sys
from pathlib import Path

import pytest
from myhdl import block, always, instance, delay, StopSimulation, Signal, intbv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hdmi_hw import (tmds_encoder, tmds_ref, tmds_decode, video_knn, knn_hdmi_core, hdmi_signals,   # noqa: E402
                     H_TOT, V_TOT, H_VIS, V_VIS, H_FP, H_SYNC, V_FP, V_SYNC, FONT,
                     IMG_X, IMG_Y, CELL_SH, BIG_X, BIG_Y, BIG_SH, GREEN_G, CTRL_TOKENS,
                     HDMI_V1_BEATS)
from tn4k_hw import board_data, cycles_per_query_core                                              # noqa: E402

DATA = board_data(n_album=40, n_queries=8)


def test_tmds_encoder_matches_model():
    rnd = random.Random(1)
    pclk = Signal(bool(0))
    data, c, de, q = Signal(intbv(0)[8:]), Signal(intbv(0)[2:]), Signal(bool(0)), Signal(intbv(0)[10:])
    stim_vals = [(rnd.randrange(256), rnd.randrange(4), rnd.random() < 0.8) for _ in range(3000)]
    stim_vals += [(v, 0, True) for v in (0, 255, 0x0F, 0xF0, 0xAA, 0x55)] * 20
    got = []

    @block
    def tb():
        dut = tmds_encoder(pclk, data, c, de, q)

        @always(delay(5))
        def clkgen():
            pclk.next = not pclk

        @instance
        def stim():
            for d, cc, e in stim_vals:
                data.next, c.next, de.next = d, cc, e
                yield pclk.posedge
                yield pclk.negedge
                got.append(int(q))
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    cnt, disparity = 0, 0
    for (d, cc, e), w in zip(stim_vals, got):
        want, cnt = tmds_ref(d, cc, e, cnt)
        assert w == want, f"dane {d:#x} c={cc} de={e}"
        kind, val = tmds_decode(w)
        assert (kind, val) == (("d", d) if e else ("c", cc))
        if e:
            disparity += 2 * bin(w).count("1") - 10
            assert abs(disparity) <= 20, "nierównowaga DC"
        else:
            disparity = 0


def render_frame(query_pixels, shown, cur, src=False, hit=True, busy=False):
    """Symulacja video_knn: 2 ramki (dane zatrzaskiwane w wygaszaniu), zwraca obraz drugiej ramki
    jako listę wierszy [(r, g, b), ...] oraz przebieg sygnałów sterujących (hsync, vsync)."""
    pclk = Signal(bool(0))
    s_shown = Signal(intbv(shown, min=0, max=12))
    s_cur = Signal(intbv(cur)[5:])
    s_src, s_hit, s_busy = Signal(bool(src)), Signal(bool(hit)), Signal(bool(busy))
    q = Signal(intbv(sum(int(v) << (4 * i) for i, v in enumerate(query_pixels)))[256:])
    tr, tg, tb_ = (Signal(intbv(0)[10:]) for _ in range(3))
    words = []

    @block
    def tb():
        dut = video_knn(pclk, s_shown, s_cur, s_src, s_hit, s_busy, q, tr, tg, tb_)

        @always(delay(5))
        def clkgen():
            pclk.next = not pclk

        @instance
        def rec():
            for _ in range(2 * H_TOT * V_TOT + 10):
                yield pclk.negedge
                words.append((int(tr), int(tg), int(tb_)))
            raise StopSimulation

        return dut, clkgen, rec

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()

    # wyrównanie: pierwszy piksel z danymi drugiej ramki
    decoded = [(tmds_decode(r), tmds_decode(g), tmds_decode(b)) for r, g, b in words]
    start = None
    for i in range(H_TOT * V_TOT, len(decoded)):
        if decoded[i][2][0] == "d" and decoded[i - 1][2][0] == "c":
            start = i
            break
    assert start is not None
    img = []
    for y in range(V_VIS):
        row = decoded[start + y * H_TOT: start + y * H_TOT + H_VIS]
        assert all(p[0][0] == "d" and p[1][0] == "d" and p[2][0] == "d" for p in row), f"linia {y}: DE"
        img.append([(p[0][1], p[1][1], p[2][1]) for p in row])
        # wygaszanie poziome: same słowa sterujące
        blank = decoded[start + y * H_TOT + H_VIS: start + y * H_TOT + H_TOT]
        assert all(p[2][0] == "c" for p in blank)
        hs = [p[2][1] & 1 for p in blank]
        assert hs == [1] * H_FP + [0] * H_SYNC + [1] * (H_TOT - H_VIS - H_FP - H_SYNC), "hsync"
    vb = decoded[start + V_VIS * H_TOT: start + V_TOT * H_TOT: H_TOT]
    vs = [p[2][1] >> 1 & 1 for p in vb]
    assert vs == [1] * V_FP + [0] * V_SYNC + [1] * (V_TOT - V_VIS - V_FP - V_SYNC), "vsync"
    return img


def check_frame(img, pixels, shown, cur):
    # obrazek zapytania: środek każdej kratki ma odcień v * 17
    for cy in range(8):
        for cx in range(8):
            x = IMG_X + (cx << CELL_SH) + 16
            y = IMG_Y + (cy << CELL_SH) + 16
            v = int(pixels[8 * cy + cx])
            assert img[y][x] == (v * 17,) * 3, f"piksel obrazka ({cx}, {cy})"
    # duża cyfra: zapalone kratki zielone, zgaszone tło
    for row in range(7):
        for col in range(5):
            on = FONT[shown * 8 + row] >> (4 - col) & 1
            p = img[BIG_Y + (row << BIG_SH) + 16][BIG_X + (col << BIG_SH) + 16]
            assert (p[1] == GREEN_G) == bool(on), f"cyfra {shown}, kratka ({col}, {row})"


def frame_for_test():
    _, X_te, _, _ = load_album_cached()
    from knn_narrow import quantise4
    pixels = quantise4(X_te[5])
    img = render_frame(pixels, shown=7, cur=12)
    check_frame(img, pixels, 7, 12)
    return img


def test_frame_content():
    frame_for_test()


_cache = {}


def load_album_cached():
    if "a" not in _cache:
        from knn_ref import load_album
        _cache["a"] = load_album()
    return _cache["a"]


@pytest.mark.parametrize("core", ["narrow", "v1"])
def test_keys_select_query(core):
    """S1 dwa razy, S2 raz -> zapytanie 1; S2 dwa razy -> zawinięcie; wynik zgodny z modelem.
    Oba rdzenie wersji z HDMI: wariant 0 i v1 z BEATS = HDMI_V1_BEATS (4)."""
    clk, pclk, key_n, seg, com, leds, txd, rxd, tr, tg, tb_ = hdmi_signals()
    n = cycles_per_query_core(len(DATA["labels"]), core, HDMI_V1_BEATS)
    DEB = 4
    seen = []

    @block
    def tb():
        dut = knn_hdmi_core(clk, pclk, key_n, seg, com, leds, txd, rxd, tr, tg, tb_, DATA,
                            CORE=core, HEARTBEAT_BIT=4, DEBOUNCE_BIT=DEB, CLK_HZ=8, BAUD=1)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @always(delay(20))
        def pclkgen():
            pclk.next = not pclk

        def press(bit):
            key_n.next = 3 ^ (1 << bit)
            for _ in range(4 << DEB):
                yield clk.negedge
            key_n.next = 3
            for _ in range(4 << DEB):
                yield clk.negedge

        @instance
        def stim():
            for _ in range(n + 50):
                yield clk.negedge
            seen.append(int(leds))
            for bit in (0, 0, 1):
                yield from press(bit)
            for _ in range(2 * n + 50):
                yield clk.negedge
            seen.append(int(leds))
            yield from press(1)
            yield from press(1)                  # 1 -> 0 -> 7 (zawinięcie)
            for _ in range(2 * n + 50):
                yield clk.negedge
            seen.append(int(leds))
            raise StopSimulation

        return dut, clkgen, pclkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    for leds_v, q in zip(seen, (0, 1, len(DATA["queries"]) - 1)):
        assert leds_v & 0xF == DATA["expected"][q], f"zapytanie {q}"
        assert leds_v >> 7 & 1 == 1


if __name__ == "__main__":
    img = frame_for_test()
    try:
        from PIL import Image
        im = Image.new("RGB", (H_VIS, V_VIS))
        im.putdata([p for row in img for p in row])
        im.save(Path(__file__).with_name("hdmi_frame.png"))
        print("zapisano hdmi_frame.png")
    except ImportError:
        print("brak Pillow - bez podglądu PNG")
