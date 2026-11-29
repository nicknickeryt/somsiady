"""Układ kNN w MyHDL - warianty przyspieszone (v1 i v2).

v1 (P = 1): jedna jednostka odległości liczy wszystkie 64 piksele naraz:
    64 bloki |a - b| + drzewo sumatorów (6 poziomów), potok 3 rejestrów.
    Z pamięci wychodzi 1 przykład na takt, więc w potoku jest naraz kilka
    przykładów; lista 3 najlepszych przyjmuje 1 odległość na takt.

v2 (P = 2, 4, 8): podział pamięci na P banków (przykład i w banku i % P,
    pod adresem i // P). Każdy bank ma własną jednostkę odległości z v1
    i własną listę 3 najlepszych (z indeksem przykładu). Na końcu drzewo
    scalania log2(P) poziomów łączy listy banków w jedną listę top-3.

Reguły remisów jak w wariancie 0 (bit w bit z modelem knn_ref):
  - lista w banku: wstawianie tylko przy odległości ściśle mniejszej, a w
    banku przykłady idą rosnąco po indeksie, więc lista jest posortowana
    po parze (odległość, indeks);
  - scalanie porównuje parę (odległość, indeks) leksykograficznie, więc wynik
    to dokładnie 3 pierwsze elementy stabilnego argsort;
  - remis głosów -> niższa cyfra.

Interfejs taki sam jak knn_hw.knn: clk, rst, start, query (64 x 5 b), done, digit.

Takty na zapytanie (od impulsu start do done):  ceil(N / P) + 6 + log2(P)
    (z BEATS = 2 / 4 kawałkami na przykład: ceil(N / P) * BEATS + 7 + log2(P))
    v1, N = 1437:  1443       (wariant 0: 96 281, czyli ok. 67x mniej)
    v2, P = 2:     726
    v2, P = 4:     368
    v2, P = 8:     189

Konwersja do Verilogu:  py knn_par.py        (knn_p1.v, knn_p2.v, knn_p4.v, knn_p8.v)
                        py knn_par.py 4      (tylko knn_p4.v)
"""

from math import ceil, log2

from myhdl import block, always_seq, always_comb, Signal, ResetSignal, intbv, enum

PIX = 64
PIPE = 4          # takty od podania adresu do odległości w rejestrze: ROM, |a-b|, suma 8, suma 64


def cycles_per_query_par(n, p=1, beats=1):
    """Takty od startu do done (z rachunku; test sprawdza je w symulacji)."""
    return ceil(n / p) * beats + PIPE + 2 + int(log2(p)) + (0 if beats == 1 else 1)


# ---------------------------------------------------------------- klocki ścieżki danych

@block
def rom(clk, addr, dout, CONTENT):
    """ROM z odczytem synchronicznym (-> pamięć blokowa)."""
    @always_seq(clk.posedge, reset=None)
    def read():
        dout.next = CONTENT[int(addr)]
    return read


@block
def absdiff_reg(clk, a, b, y):
    """|a - b| dla jednego piksela, wynik w rejestrze (1. stopień potoku)."""
    @always_seq(clk.posedge, reset=None)
    def f():
        if a >= b:
            y.next = a - b
        else:
            y.next = b - a
    return f


@block
def add2(a, b, s):
    @always_comb
    def f():
        s.next = a + b
    return f


@block
def add2_reg(clk, a, b, s):
    @always_seq(clk.posedge, reset=None)
    def f():
        s.next = a + b
    return f


@block
def dist_unit(clk, word, q, dist, PIX_BITS=5):
    """Odległość L1 wszystkich pikseli słowa naraz (64, a przy BEATS = 2 / 4: 32 / 16).

    word, q: piksele po PIX_BITS bitów (piksel j na bitach [PIX_BITS*j + PIX_BITS-1 : PIX_BITS*j]).
    dist: odległość, ważna 3 takty po word (rejestr po |a-b|, po poziomie 3 i po ostatnim).
    Drzewo dla 64 pikseli: 64 -> 32 -> 16 -> 8 (rejestr) -> 4 -> 2 -> 1 (rejestr).
    """
    npix = len(word) // PIX_BITS
    n_levels = int(log2(npix))
    assert 2 ** n_levels == npix and n_levels >= 4
    REG_LEVELS = (3, n_levels)
    insts = []
    level = []
    for p in range(npix):
        lo = PIX_BITS * p
        d = Signal(intbv(0)[PIX_BITS:])
        insts.append(absdiff_reg(clk, word(lo + PIX_BITS, lo), q(lo + PIX_BITS, lo), d))
        level.append(d)
    lvl = 0
    while len(level) > 1:
        lvl += 1
        w = len(level[0]) + 1
        nxt = []
        for k in range(len(level) // 2):
            s = Signal(intbv(0)[w:]) if len(level) > 2 else dist
            if lvl in REG_LEVELS:
                insts.append(add2_reg(clk, level[2 * k], level[2 * k + 1], s))
            else:
                insts.append(add2(level[2 * k], level[2 * k + 1], s))
            nxt.append(s)
        level = nxt
    return insts


@block
def top3(clk, clr, v, d, lab, idx, d0, d1, d2, l0, l1, l2, i0, i1, i2, D_MAX, I_MAX):
    """Lista 3 najlepszych: wstawianie przy odległości ściśle mniejszej, 1 kandydat na takt."""
    @always_seq(clk.posedge, reset=None)
    def f():
        if clr:
            d0.next = D_MAX
            d1.next = D_MAX
            d2.next = D_MAX
            i0.next = I_MAX
            i1.next = I_MAX
            i2.next = I_MAX
            l0.next = 0
            l1.next = 0
            l2.next = 0
        elif v:
            if d < d0:
                d2.next = d1
                l2.next = l1
                i2.next = i1
                d1.next = d0
                l1.next = l0
                i1.next = i0
                d0.next = d
                l0.next = lab
                i0.next = idx
            elif d < d1:
                d2.next = d1
                l2.next = l1
                i2.next = i1
                d1.next = d
                l1.next = lab
                i1.next = idx
            elif d < d2:
                d2.next = d
                l2.next = lab
                i2.next = idx
    return f


@block
def merge3(clk, a, b, o):
    """Scalenie dwóch posortowanych list top-3 w jedną (rejestr na wyjściu).

    a, b, o: krotki (d0, d1, d2, l0, l1, l2, i0, i1, i2). Porządek: para (d, i),
    leksykograficznie - przy równej odległości wcześniej niższy indeks.
    """
    ad0, ad1, ad2, al0, al1, al2, ai0, ai1, ai2 = a
    bd0, bd1, bd2, bl0, bl1, bl2, bi0, bi1, bi2 = b
    od0, od1, od2, ol0, ol1, ol2, oi0, oi1, oi2 = o

    # x < y  <=>  dx < dy  lub  (dx == dy i ix < iy)
    a0b0, a1b0, a2b0, a1b1 = [Signal(bool(0)) for _ in range(4)]
    b1a0, b2a0, b1a1 = [Signal(bool(0)) for _ in range(3)]

    @always_comb
    def cmp():
        a0b0.next = (ad0 < bd0) or (ad0 == bd0 and ai0 < bi0)
        a1b0.next = (ad1 < bd0) or (ad1 == bd0 and ai1 < bi0)
        a2b0.next = (ad2 < bd0) or (ad2 == bd0 and ai2 < bi0)
        a1b1.next = (ad1 < bd1) or (ad1 == bd1 and ai1 < bi1)
        b1a0.next = (bd1 < ad0) or (bd1 == ad0 and bi1 < ai0)
        b2a0.next = (bd2 < ad0) or (bd2 == ad0 and bi2 < ai0)
        b1a1.next = (bd1 < ad1) or (bd1 == ad1 and bi1 < ai1)

    @always_seq(clk.posedge, reset=None)
    def sel():
        if a0b0:                       # 1. = a0
            od0.next = ad0
            ol0.next = al0
            oi0.next = ai0
            if a1b0:                   # 2. = a1
                od1.next = ad1
                ol1.next = al1
                oi1.next = ai1
                if a2b0:               # 3. = min(a2, b0)
                    od2.next = ad2
                    ol2.next = al2
                    oi2.next = ai2
                else:
                    od2.next = bd0
                    ol2.next = bl0
                    oi2.next = bi0
            else:                      # 2. = b0, 3. = min(a1, b1)
                od1.next = bd0
                ol1.next = bl0
                oi1.next = bi0
                if a1b1:
                    od2.next = ad1
                    ol2.next = al1
                    oi2.next = ai1
                else:
                    od2.next = bd1
                    ol2.next = bl1
                    oi2.next = bi1
        else:                          # 1. = b0
            od0.next = bd0
            ol0.next = bl0
            oi0.next = bi0
            if b1a0:                   # 2. = b1
                od1.next = bd1
                ol1.next = bl1
                oi1.next = bi1
                if b2a0:               # 3. = min(b2, a0)
                    od2.next = bd2
                    ol2.next = bl2
                    oi2.next = bi2
                else:
                    od2.next = ad0
                    ol2.next = al0
                    oi2.next = ai0
            else:                      # 2. = a0, 3. = min(b1, a1)
                od1.next = ad0
                ol1.next = al0
                oi1.next = ai0
                if b1a1:
                    od2.next = bd1
                    ol2.next = bl1
                    oi2.next = bi1
                else:
                    od2.next = ad1
                    ol2.next = al1
                    oi2.next = ai1

    return cmp, sel


@block
def bank(clk, clr, iss, addr, q, out, WORDS, LABELS, B, P, D_BITS, I_BITS, PIX_BITS=5, BEATS=1):
    """Jeden bank: ROM przykładów i etykiet, jednostka odległości, własna lista top-3.

    Bank B trzyma przykłady o indeksach B, B + P, B + 2P, ...; pod adresem k leży
    przykład k * P + B. out: krotka sygnałów top-3 (d0..d2, l0..l2, i0..i2).

    BEATS > 1: przykład zajmuje BEATS kolejnych słów po 64 / BEATS pikseli (adres
    k * BEATS + c), q to odpowiadający kawałek zapytania, a sumy częściowe zbiera
    dodatkowy akumulator (1 takt więcej opóźnienia).
    """
    n_b = len(WORDS)
    WORD = PIX * PIX_BITS
    WB = WORD // BEATS
    LB = int(log2(BEATS))
    depth = addr.max
    chunks = []
    for w in WORDS:
        for c in range(BEATS):
            chunks.append((int(w) >> (c * WB)) & (2 ** WB - 1))
    words = tuple(chunks) + (0,) * (depth - len(chunks))

    word = Signal(intbv(0)[WB:])
    label = Signal(intbv(0)[4:])
    r_w = rom(clk, addr, word, words)
    if BEATS == 1:
        labels = tuple(int(l) for l in LABELS) + (0,) * (depth - n_b)
        r_l = rom(clk, addr, label, labels)
    else:
        l_depth = max(depth // BEATS, 2)
        labels = tuple(int(l) for l in LABELS) + (0,) * (l_depth - n_b)
        paddr = Signal(intbv(0, min=0, max=l_depth))

        @always_comb
        def pattern_addr():
            paddr.next = addr >> LB

        r_l = [rom(clk, paddr, label, labels), pattern_addr]

    part = Signal(intbv(0)[PIX_BITS + int(log2(WB // PIX_BITS)):])
    du = dist_unit(clk, word, q, part, PIX_BITS)

    # potok sterowania równoległy do danych: ważność, etykieta, indeks
    v1, v2, v3, v4 = [Signal(bool(0)) for _ in range(4)]
    la1, la2, la3 = [Signal(intbv(0)[4:]) for _ in range(3)]
    ix1, ix2, ix3, ix4 = [Signal(intbv(0)[I_BITS:]) for _ in range(4)]
    d0, d1, d2, l0, l1, l2, i0, i1, i2 = out

    if BEATS == 1:
        @always_seq(clk.posedge, reset=None)
        def pipe():
            v1.next = iss and addr < n_b           # takt odczytu ROM
            ix1.next = addr * P + B
            v2.next = v1                           # |a - b|
            la1.next = label
            ix2.next = ix1
            v3.next = v2                           # suma 8
            la2.next = la1
            ix3.next = ix2
            v4.next = v3                           # suma 64 = dist
            la3.next = la2
            ix4.next = ix3

        t3 = top3(clk, clr, v4, part, la3, ix4, d0, d1, d2, l0, l1, l2, i0, i1, i2,
                  2 ** D_BITS - 1, 2 ** I_BITS - 1)
        return r_w, r_l, du, pipe, t3

    f1, f2, f3, f4 = [Signal(bool(0)) for _ in range(4)]     # pierwszy kawałek przykładu
    e1, e2, e3, e4 = [Signal(bool(0)) for _ in range(4)]     # ostatni kawałek przykładu
    la4 = Signal(intbv(0)[4:])
    ix5 = Signal(intbv(0)[I_BITS:])
    v5 = Signal(bool(0))
    acc = Signal(intbv(0)[D_BITS:])

    @always_seq(clk.posedge, reset=None)
    def pipe_beats():
        v1.next = iss and addr < n_b * BEATS
        f1.next = addr[LB:] == 0
        e1.next = addr[LB:] == BEATS - 1
        ix1.next = (addr >> LB) * P + B
        v2.next = v1
        f2.next = f1
        e2.next = e1
        la1.next = label
        ix2.next = ix1
        v3.next = v2
        f3.next = f2
        e3.next = e2
        la2.next = la1
        ix3.next = ix2
        v4.next = v3
        f4.next = f3
        e4.next = e3
        la3.next = la2
        ix4.next = ix3
        # akumulator sum częściowych: po ostatnim kawałku acc = odległość przykładu
        if f4:
            acc.next = part
        elif v4:
            acc.next = acc + part
        v5.next = v4 and e4
        la4.next = la3
        ix5.next = ix4

    t3 = top3(clk, clr, v5, acc, la4, ix5, d0, d1, d2, l0, l1, l2, i0, i1, i2,
              2 ** D_BITS - 1, 2 ** I_BITS - 1)
    return r_w, r_l, du, pipe_beats, t3


# ---------------------------------------------------------------- układ

def triple(D_BITS, I_BITS):
    return tuple([Signal(intbv(0)[D_BITS:]) for _ in range(3)]
                 + [Signal(intbv(0)[4:]) for _ in range(3)]
                 + [Signal(intbv(0)[I_BITS:]) for _ in range(3)])


@block
def knn_par(clk, rst, start, query, done, digit, ALBUM, LABELS, P=1, PIX_BITS=5, BEATS=1):
    """kNN z P bankami (P = 1: wariant v1, P = 2/4/8: wariant v2).

    BEATS = 1: cały przykład w jednym takcie (64 piksele naraz).
    BEATS = 2 / 4: przykład w 2 / 4 taktach po 32 / 16 pikseli. Węższe słowo pamięci
    (np. pod Tang Nano 4K, gdzie blok BSRAM oddaje najwyżej 18 b na takt).
    """
    assert P >= 1 and (P & (P - 1)) == 0, "P musi być potęgą 2"
    assert BEATS in (1, 2, 4), "BEATS: 1, 2 albo 4"
    N = len(ALBUM)
    K = ceil(N / P)                          # przykładów na bank
    KA = K * BEATS                           # adresów na bank
    EXTRA = 0 if BEATS == 1 else 1           # akumulator sum częściowych
    M = int(log2(P))                         # poziomów drzewa scalania
    WORD = PIX * PIX_BITS
    D_BITS = PIX_BITS + 6
    I_BITS = max(1, (N - 1).bit_length() + 1)   # +1: wartość „pusta” I_MAX > każdego indeksu

    WB = WORD // BEATS
    q = Signal(intbv(0)[WORD:])
    qh = Signal(intbv(0)[WB:])               # kawałek zapytania do bieżącego słowa (BEATS > 1)
    addr = Signal(intbv(0, min=0, max=max(KA, 2)))
    iss = Signal(bool(0))                    # trwa wydawanie adresów
    clr = Signal(bool(0))

    insts = []
    lists = []
    for b in range(P):
        out = triple(D_BITS, I_BITS)
        insts.append(bank(clk, clr, iss, addr, q if BEATS == 1 else qh, out,
                          ALBUM[b::P], LABELS[b::P], b, P, D_BITS, I_BITS, PIX_BITS, BEATS))
        lists.append(out)
    while len(lists) > 1:                    # drzewo scalania, rejestr na każdym poziomie
        nxt = []
        for k in range(len(lists) // 2):
            o = triple(D_BITS, I_BITS)
            insts.append(merge3(clk, lists[2 * k], lists[2 * k + 1], o))
            nxt.append(o)
        lists = nxt
    _, _, _, fl0, fl1, fl2, _, _, _ = lists[0]

    t_state = enum("IDLE", "RUN", "DRAIN", "VOTE")
    state = Signal(t_state.IDLE)
    drain_cnt = Signal(intbv(0, min=0, max=PIPE + M + EXTRA + 2))

    if BEATS > 1:
        qrot = Signal(intbv(0)[WORD:])       # zapytanie obracane o kawałek co takt RUN

        @always_seq(clk.posedge, reset=None)
        def query_chunks():
            if state == t_state.IDLE:
                qrot.next = query
            elif state == t_state.RUN:
                qrot.next = (qrot >> WB) | (qrot[WB:] << (WORD - WB))
            qh.next = qrot[WB:]              # w takcie odczytu słowa o adresie a: kawałek a % BEATS

        insts.append(query_chunks)

    @always_seq(clk.posedge, reset=rst)
    def fsm():
        done.next = 0
        clr.next = 0
        if state == t_state.IDLE:
            if start:
                q.next = query
                clr.next = 1                 # czyści listy banków
                addr.next = 0
                iss.next = 1
                state.next = t_state.RUN

        elif state == t_state.RUN:           # 1 adres na takt do każdego banku
            if addr == KA - 1:
                iss.next = 0
                drain_cnt.next = 0
                state.next = t_state.DRAIN
            else:
                addr.next = addr + 1

        elif state == t_state.DRAIN:         # opróżnienie potoku i drzewa scalania
            if drain_cnt == PIPE + M + EXTRA - 1:
                state.next = t_state.VOTE
            else:
                drain_cnt.next = drain_cnt + 1

        elif state == t_state.VOTE:          # remis głosów -> niższa cyfra
            if fl1 == fl2:
                digit.next = fl1
            elif fl0 == fl1 or fl0 == fl2:
                digit.next = fl0
            elif fl0 <= fl1 and fl0 <= fl2:
                digit.next = fl0
            elif fl1 <= fl2:
                digit.next = fl1
            else:
                digit.next = fl2
            done.next = 1
            state.next = t_state.IDLE

    return insts, fsm


def signals(pix_bits=5):
    clk = Signal(bool(0))
    rst = ResetSignal(0, active=1, isasync=False)
    start = Signal(bool(0))
    query = Signal(intbv(0)[PIX * pix_bits:])
    done = Signal(bool(0))
    digit = Signal(intbv(0)[4:])
    return clk, rst, start, query, done, digit


def convert(p=1, path=".", n=None, beats=1, initial_values=False):
    """Konwersja do Verilogu (moduł knn_p<P>) z albumem z knn_ref.

    initial_values=False (domyślnie): bez wartości początkowych rejestrów. Vivado nie umie
    wciągnąć do BRAM rejestru adresu ROM z wartością początkową (ostrzeżenie Synth 8-6040
    „addr_reg_rep ... cannot be packed in BRAM/URAM because of presence of initial value”)
    i przy P = 4 zrobił z albumu ROM w LUT. Układ ma reset (rst), więc wartości początkowe
    nie są potrzebne. Wersja na Tang Nano 4K (tn4k_hw.py) ma własną konwersję z wartościami
    początkowymi (tam nie ma resetu z zewnątrz).
    Dodatkowo ROM-y albumu i etykiet dostają atrybut (* rom_style = "block" *).
    """
    from pathlib import Path
    from knn_ref import load_album, pack
    X_tr, _, y_tr, _ = load_album()
    album = [pack(x) for x in X_tr[:n]]
    labels = [int(l) for l in y_tr[:n]]
    name = f"knn_p{p}" if beats == 1 else f"knn_p{p}_b{beats}"
    inst = knn_par(*signals(), album, labels, P=p, BEATS=beats)
    inst.convert(hdl="Verilog", path=path, name=name, testbench=False,
                 initial_values=initial_values)
    add_rom_style(Path(path) / f"{name}.v")
    return name


def add_rom_style(vfile):
    """Atrybut rom_style = "block" przy rejestrach wyjściowych ROM (…_word, …_label)."""
    import re
    text = open(vfile).read()
    text, k = re.subn(r"^(reg (?:\[\d+:0\] )?\w+_(?:word|label)\b)",
                      r'(* rom_style = "block" *) \1', text, flags=re.M)
    assert k >= 2, "nie znaleziono rejestrów ROM"
    open(vfile, "w").write(text)


if __name__ == "__main__":
    import sys
    ps = [int(a) for a in sys.argv[1:]] or [1, 2, 4, 8]
    for p in ps:
        print(f"zapisano {convert(p)}.v")
