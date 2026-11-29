"""Przebiegi czasowe wariantu 0 do ilustracji (slajd / raport): plik knn_wave.vcd.

Mały album (4 wzorce), jedno zapytanie - cała klasyfikacja mieści się na jednym ekranie
(4 * 67 + 2 = 270 taktów). Otwórz knn_wave.vcd w GTKWave albo Surfer;
gotowy obrazek na slajd: knn_wave.png.

    py wave_knn.py
"""

import numpy as np
from myhdl import block, always, instance, delay, StopSimulation

from knn_hw import knn, signals
from knn_ref import load_album, pack, knn_argsort

X_TR, X_TE, Y_TR, Y_TE = load_album()
X, Y = X_TR[:4], Y_TR[:4]                 # 4 wzorce z albumu
Q = X_TE[0]                               # zapytanie


@block
def knn_wave():
    clk, rst, start, query, done, digit = signals()
    dut = knn(clk, rst, start, query, done, digit,
              [pack(x) for x in X], [int(l) for l in Y])

    @always(delay(5))
    def clkgen():
        clk.next = not clk

    @instance
    def stim():
        rst.next = 1
        for _ in range(3):
            yield clk.negedge
        rst.next = 0
        yield clk.negedge
        query.next = pack(Q)
        start.next = 1
        yield clk.negedge
        start.next = 0
        while not done:
            yield clk.negedge
        for _ in range(30):                # chwila po done, żeby było widać wynik
            yield clk.negedge
        print(f"układ: {int(digit)}, model: {knn_argsort(X, Y, Q)}, "
              f"odległości: {np.abs(X - Q).sum(axis=1).tolist()}, etykiety: {Y.tolist()}")
        raise StopSimulation

    return dut, clkgen, stim


# ---------------------------------------------------------------- obrazek na slajd (bez GTKWave)

def read_vcd(path, names):
    """Minimalny czytnik VCD: {nazwa: [(czas, wartość)]} dla sygnałów z zakresu knn0."""
    ids, out, scope, t = {}, {n: [] for n in names}, [], 0
    for line in open(path, encoding="ascii"):
        tok = line.split()
        if not tok:
            continue
        if tok[0] == "$scope":
            scope.append(tok[2])
        elif tok[0] == "$upscope":
            scope.pop()
        elif tok[0] == "$var" and scope[-1:] == ["knn0"] and tok[4] in names:
            ids[tok[3]] = tok[4]
        elif tok[0].startswith("#"):
            t = int(tok[0][1:])
        elif tok[0][0] in "b" and len(tok) == 2 and tok[1] in ids:
            out[ids[tok[1]]].append((t, int(tok[0][1:], 2)))
        elif tok[0][0] == "s" and len(tok) == 2 and tok[1] in ids:
            out[ids[tok[1]]].append((t, tok[0][1:]))
        elif tok[0][0] in "01" and tok[0][1:] in ids:
            out[ids[tok[0][1:]]].append((t, int(tok[0][0])))
    out["_end"] = t
    return out


def plot(vcd="knn_wave.vcd", png="knn_wave.png"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [("start", "start"), ("state", "stan"), ("i", "wzorzec i"), ("j", "piksel j"),
            ("acc", "odległość acc"), ("d0", "d0 (najbliższy)"), ("done", "done"), ("digit", "digit")]
    data = read_vcd(vcd, [r[0] for r in rows])
    t_end = data.pop("_end")
    ink, mute = "#1f2a44", "#8a94a6"
    fig, axes = plt.subplots(len(rows), 1, figsize=(12, 6), sharex=True)
    for ax, (name, label) in zip(axes, rows):
        ch = data[name] + [(t_end, data[name][-1][1])]
        ax.set_ylabel(label, rotation=0, ha="right", va="center", fontsize=9, color=ink)
        ax.set_yticks([])
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(mute)
        if name in ("start", "done"):                       # sygnały 1-bitowe: przebieg
            ax.step([t for t, _ in ch], [v for _, v in ch], where="post", color=ink, lw=1.5)
            ax.set_ylim(-0.3, 1.3)
        elif name in ("acc",):                              # liczba narastająca: wykres
            ax.step([t for t, _ in ch], [v for _, v in ch], where="post", color=ink, lw=1.2)
        else:                                               # magistrala: odcinki z wartością
            for (t0, v), (t1, _) in zip(ch, ch[1:]):
                if t1 <= t0:
                    continue
                ax.plot([t0, t1], [0, 0], color=mute, lw=0.8)
                ax.plot([t0, t0], [-0.4, 0.4], color=mute, lw=0.8)
                if (t1 - t0) >= 60 or name in ("state", "digit"):
                    txt = v if isinstance(v, str) else ("∞ (2047)" if v == 2047 else str(v))
                    if (t1 - t0) >= 25:
                        ax.text((t0 + t1) / 2, 0.15, txt, ha="center", va="bottom",
                                fontsize=7, color=ink)
            ax.set_ylim(-0.6, 1.0)
    axes[-1].set_xlabel("czas [ns] (zegar 100 MHz, 1 takt = 10 ns)", color=ink)
    fig.suptitle("Wariant 0: 4 wzorce po 67 taktów, potem głosowanie i done "
                 "(4 · 67 + 2 = 270 taktów)", color=ink, fontsize=11, x=0.02, ha="left")
    fig.tight_layout()
    fig.savefig(png, dpi=150)
    print(f"zapisano {png}")


if __name__ == "__main__":
    tb = knn_wave()
    tb.config_sim(trace=True)             # zapisuje knn_wave.vcd (nazwa bloku)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    print("zapisano knn_wave.vcd")
    plot()
