"""Układ kNN z „wąską” pamięcią albumu - wersja pod małe FPGA (np. Tang Nano 4K).

Ten sam algorytm co knn_hw.knn (jedna jednostka odległości, piksel na takt,
top-3 przez wstawianie, te same reguły remisów), inna organizacja pamięci:

    knn_hw.knn:   1 przykład  = 1 słowo 320 b (64 px x 5 b)  -> szeroka pamięć
    knn_narrow:   1 przykład  = 16 słów po 16 b (4 px x 4 b) -> wąska, głęboka pamięć

Wąskie słowo pasuje do bloków pamięci (np. 1024 x 18 b), więc narzędzie łatwo
je rozmieszcza; piksele 4-bitowe (0-15) - zakres jak w bibliotece cyfra8x8.
Kolejne słowo jest pobierane z wyprzedzeniem, w trakcie liczenia bieżącego.

Takty na zapytanie (od impulsu start do done): N * (64 + 1) + 4  (dla N = 512: 33 284)
"""

from myhdl import block, always_seq, always_comb, Signal, intbv, enum

PIX = 64


def quantise4(x):
    """Piksele 0-16 -> 0-15 (round(x * 15 / 16)), jak w export_fpga i cyfra8x8."""
    return [(2 * int(v) * 15 + 16) // 32 for v in x]


def pack_words(x, pix_bits=4, ppw=4):
    """Przykład (64 piksele, już w zakresie pix_bits) -> 64/ppw słów; piksel 0 w najmłodszych bitach słowa 0."""
    words = []
    for w in range(PIX // ppw):
        word = 0
        for k in range(ppw):
            v = int(x[w * ppw + k])
            assert 0 <= v < 2 ** pix_bits
            word |= v << (pix_bits * k)
        words.append(word)
    return words


def pack_query(x, pix_bits=4):
    word = 0
    for j, v in enumerate(x):
        word |= int(v) << (pix_bits * j)
    return word


def cycles_per_query_narrow(n):
    return n * (PIX + 1) + 4         # start, PRIME, FIRST, N x (64 CALC + INSERT), VOTE


@block
def rom_sync(clk, addr, dout, CONTENT):
    @always_seq(clk.posedge, reset=None)
    def read():
        dout.next = CONTENT[int(addr)]
    return read


@block
def knn_narrow(clk, rst, start, query, done, digit, WORDS, LABELS, PIX_BITS=4, PPW=4):
    N = len(LABELS)
    WPE = PIX // PPW                        # słów na przykład
    WW = PIX_BITS * PPW                     # szerokość słowa pamięci
    QW = PIX * PIX_BITS                     # szerokość zapytania
    ACC_BITS = PIX_BITS + 6
    D_MAX = 2 ** ACC_BITS - 1
    assert len(WORDS) == N * WPE and PPW >= 3   # pobieranie z wyprzedzeniem potrzebuje >= 3 pikseli na słowo

    addr = Signal(intbv(0, min=0, max=N * WPE))
    word = Signal(intbv(0)[WW:])
    rom_w = rom_sync(clk, addr, word, tuple(int(w) for w in WORDS))
    lab_addr = Signal(intbv(0, min=0, max=N + 1))
    label = Signal(intbv(0)[4:])
    rom_l = rom_sync(clk, lab_addr, label, tuple(int(l) for l in LABELS))

    t_st = enum("IDLE", "PRIME", "FIRST", "CALC", "INSERT", "VOTE")
    st = Signal(t_st.IDLE)
    i = Signal(intbv(0, min=0, max=N + 1))
    k = Signal(intbv(0, min=0, max=PPW))            # piksel w słowie
    w = Signal(intbv(0, min=0, max=WPE))            # słowo w przykładzie
    ex_sh = Signal(intbv(0)[WW:])
    q_sh = Signal(intbv(0)[QW:])
    acc = Signal(intbv(0, min=0, max=2 ** ACC_BITS))
    d0, d1, d2 = [Signal(intbv(D_MAX, min=0, max=2 ** ACC_BITS)) for _ in range(3)]
    l0, l1, l2 = [Signal(intbv(0)[4:]) for _ in range(3)]

    px_e = Signal(intbv(0)[PIX_BITS:])
    px_q = Signal(intbv(0)[PIX_BITS:])
    diff = Signal(intbv(0)[PIX_BITS:])

    @always_comb
    def pixels():
        px_e.next = ex_sh[PIX_BITS:]
        px_q.next = q_sh[PIX_BITS:]

    @always_comb
    def absdiff():
        if px_q >= px_e:
            diff.next = px_q - px_e
        else:
            diff.next = px_e - px_q

    @always_seq(clk.posedge, reset=rst)
    def fsm():
        done.next = 0
        if st == t_st.IDLE:
            if start:
                q_sh.next = query
                d0.next = D_MAX
                d1.next = D_MAX
                d2.next = D_MAX
                i.next = 0
                addr.next = 0
                lab_addr.next = 0
                st.next = t_st.PRIME
        elif st == t_st.PRIME:                     # pamięć oddaje słowo 0 na tym zboczu
            st.next = t_st.FIRST
        elif st == t_st.FIRST:                     # słowo 0 do rejestru, start liczenia
            ex_sh.next = word
            addr.next = 1
            acc.next = 0
            k.next = 0
            w.next = 0
            st.next = t_st.CALC
        elif st == t_st.CALC:                      # jeden piksel na takt
            acc.next = acc + diff
            q_sh.next = (q_sh >> PIX_BITS) | (q_sh[PIX_BITS:] << (QW - PIX_BITS))
            if k == PPW - 1:                       # ostatni piksel słowa: następne słowo już czeka
                ex_sh.next = word
                k.next = 0
                if addr < N * WPE - 1:
                    addr.next = addr + 1
                if w == WPE - 1:
                    w.next = 0
                    st.next = t_st.INSERT
                else:
                    w.next = w + 1
            else:
                ex_sh.next = ex_sh >> PIX_BITS
                k.next = k + 1
        elif st == t_st.INSERT:                    # ściśle <: przy remisie zostaje niższy indeks
            if acc < d0:
                d2.next = d1
                l2.next = l1
                d1.next = d0
                l1.next = l0
                d0.next = acc
                l0.next = label
            elif acc < d1:
                d2.next = d1
                l2.next = l1
                d1.next = acc
                l1.next = label
            elif acc < d2:
                d2.next = acc
                l2.next = label
            acc.next = 0
            if i == N - 1:
                st.next = t_st.VOTE
            else:
                i.next = i + 1
                lab_addr.next = i + 1
                st.next = t_st.CALC
        elif st == t_st.VOTE:                      # remis głosów -> niższa cyfra
            if l1 == l2:
                digit.next = l1
            elif l0 == l1 or l0 == l2:
                digit.next = l0
            elif l0 <= l1 and l0 <= l2:
                digit.next = l0
            elif l1 <= l2:
                digit.next = l1
            else:
                digit.next = l2
            done.next = 1
            st.next = t_st.IDLE

    return rom_w, rom_l, pixels, absdiff, fsm
