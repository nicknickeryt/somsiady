"""Układ kNN w MyHDL - wariant 0 (punkt odniesienia).

Jedna jednostka odległości: przykłady z albumu czytane po kolei z ROM,
jeden piksel na takt, lista 3 najlepszych przez wstawianie, głosowanie.

Interfejs:
    clk, rst          zegar, reset synchroniczny (aktywny 1)
    start             1 przez takt w stanie bezczynności -> start klasyfikacji
    query             zapytanie: 64 piksele po PIX_BITS bitów (piksel j na bitach [5j+4:5j])
    done              1 przez jeden takt, gdy wynik gotowy
    digit             rozpoznana cyfra 0-9 (ważna od done do następnego startu)

Takty na zapytanie: N * (64 + 3) + 2, dla N = 1437 to 96 281.

Konwersja do Verilogu:  py knn_hw.py   (zapisuje knn.v z pełnym albumem)
"""

from myhdl import block, always_seq, always_comb, Signal, ResetSignal, intbv, enum

PIX = 64


@block
def rom(clk, addr, dout, CONTENT):
    """ROM z odczytem synchronicznym: dane takt po podaniu adresu (-> pamięć blokowa)."""
    @always_seq(clk.posedge, reset=None)
    def read():
        dout.next = CONTENT[int(addr)]
    return read


@block
def knn(clk, rst, start, query, done, digit, ALBUM, LABELS, PIX_BITS=5):
    N = len(ALBUM)
    WORD = PIX * PIX_BITS
    ACC_BITS = PIX_BITS + 6                 # 64 * (2**PIX_BITS - 1) mieści się zawsze
    D_MAX = 2 ** ACC_BITS - 1               # „nieskończoność” na start listy najlepszych

    # --- pamięci: album i etykiety (ten sam adres)
    addr = Signal(intbv(0, min=0, max=max(N, 2)))
    word = Signal(intbv(0)[WORD:])
    label = Signal(intbv(0)[4:])
    rom_album = rom(clk, addr, word, tuple(int(w) for w in ALBUM))
    rom_label = rom(clk, addr, label, tuple(int(l) for l in LABELS))

    # --- ścieżka danych
    t_state = enum("IDLE", "FETCH", "LOAD", "CALC", "INSERT", "VOTE")
    state = Signal(t_state.IDLE)
    i = Signal(intbv(0, min=0, max=N + 1))           # numer przykładu
    j = Signal(intbv(0, min=0, max=PIX + 1))         # numer piksela
    ex_sh = Signal(intbv(0)[WORD:])                  # przykład, przesuwany o piksel na takt
    q_sh = Signal(intbv(0)[WORD:])                   # zapytanie, przesuwane tak samo
    acc = Signal(intbv(0, min=0, max=2 ** ACC_BITS))
    lab = Signal(intbv(0)[4:])                       # etykieta bieżącego przykładu
    d0, d1, d2 = [Signal(intbv(D_MAX, min=0, max=2 ** ACC_BITS)) for _ in range(3)]
    l0, l1, l2 = [Signal(intbv(0)[4:]) for _ in range(3)]

    # |a - b| dla najmłodszych pikseli obu rejestrów (kombinacyjnie)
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
        if state == t_state.IDLE:
            if start:
                q_sh.next = query
                d0.next = D_MAX
                d1.next = D_MAX
                d2.next = D_MAX
                i.next = 0
                addr.next = 0
                state.next = t_state.FETCH

        elif state == t_state.FETCH:          # adres podany, ROM odda słowo w następnym takcie
            state.next = t_state.LOAD

        elif state == t_state.LOAD:           # słowo z ROM -> rejestr przesuwny
            ex_sh.next = word
            lab.next = label
            acc.next = 0
            j.next = 0
            state.next = t_state.CALC

        elif state == t_state.CALC:           # jeden piksel na takt
            acc.next = acc + diff
            ex_sh.next = ex_sh >> PIX_BITS
            q_sh.next = (q_sh >> PIX_BITS) | (q_sh[PIX_BITS:] << (WORD - PIX_BITS))  # obrót
            if j == PIX - 1:
                state.next = t_state.INSERT
            else:
                j.next = j + 1

        elif state == t_state.INSERT:         # wstawienie do listy 3 najlepszych (ściśle <)
            if acc < d0:
                d2.next = d1
                l2.next = l1
                d1.next = d0
                l1.next = l0
                d0.next = acc
                l0.next = lab
            elif acc < d1:
                d2.next = d1
                l2.next = l1
                d1.next = acc
                l1.next = lab
            elif acc < d2:
                d2.next = acc
                l2.next = lab
            if i == N - 1:
                state.next = t_state.VOTE
            else:
                i.next = i + 1
                addr.next = i + 1
                state.next = t_state.FETCH

        elif state == t_state.VOTE:           # remis głosów -> niższa cyfra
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
            state.next = t_state.IDLE

    return rom_album, rom_label, pixels, absdiff, fsm


def cycles_per_query(n):
    """Liczba taktów od startu do done (z rachunku; test sprawdza ją w symulacji)."""
    return n * (PIX + 3) + 2


def signals(pix_bits=5):
    clk = Signal(bool(0))
    rst = ResetSignal(0, active=1, isasync=False)
    start = Signal(bool(0))
    query = Signal(intbv(0)[PIX * pix_bits:])
    done = Signal(bool(0))
    digit = Signal(intbv(0)[4:])
    return clk, rst, start, query, done, digit


def convert(path=".", n=None):
    """Konwersja do Verilogu z albumem z knn_ref (opcjonalnie tylko pierwsze n przykładów)."""
    from knn_ref import load_album, pack
    X_tr, _, y_tr, _ = load_album()
    album = [pack(x) for x in X_tr[:n]]
    labels = [int(l) for l in y_tr[:n]]
    inst = knn(*signals(), album, labels)
    inst.convert(hdl="Verilog", path=path, name="knn", testbench=False)


if __name__ == "__main__":
    convert()
    print("zapisano knn.v")
