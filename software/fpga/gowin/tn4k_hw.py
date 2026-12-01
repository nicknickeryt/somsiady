"""kNN na płytce FPGA TestBench 1.0 z Tang Nano 4K (GW1NSR-LV4C): przyciski, 7-seg, diody, UART.

Tang Nano 4K nie ma USB-UART do FPGA (BL702 służy tylko jako JTAG), dlatego
zapytania testowe są zapisane w układzie, a wybiera się je przełącznikami:

    SW0..SW4  numer zapytania 0-31 (pierwsze 32 obrazki zbioru testowego X_te)
    SW6       odwraca polaryzację COM wyświetlacza   } ustaw tak, żeby wyświetlacz świecił
    SW7       odwraca polaryzację segmentów          } (typ wyświetlacza nieznany)

Zmiana przełączników SW0..SW4 od razu uruchamia klasyfikację.

UART (115200 bodów, 8N1, przejściówka USB-UART 3,3 V; masa do masy):
    TX, pin 46 -> RX przejściówki: po każdym wyniku ta sama cyfra co na 7-seg jako tekst,
                 znak '0'..'9' i koniec linii "\r\n" (wynik z przycisków albo z UART).
    RX, pin 44 <- TX przejściówki: zapytanie z komputera, ramka jak w knn_top (board_hw.py):
                 0xFF, potem 64 bajty pikseli 0-16 wiersz po wierszu. Układ sam skaluje
                 piksele do 0-15 (round(v * 15 / 16), jak quantise4), liczy i odsyła cyfrę.
                 0xFF w dowolnym miejscu zaczyna ramkę od nowa.
    Przyciski działają dalej: zmiana SW0..SW4 liczy zapytanie z pamięci układu.

    wyświetlacz 7-seg   rozpoznana cyfra (wszystkie 4 pozycje mają wspólny COM)
    D0..D3              cyfra binarnie
    D4                  układ liczy
    D5                  miga ok. 1,6 Hz - zegar działa
    D6                  wynik = prawdziwa etykieta obrazka (trafione)
    D7                  wynik = odpowiedź modelu w Pythonie (zgodność bit w bit)
                        (D6 i D7 tylko dla zapytań z przycisków; przy zapytaniu z UART
                        zgaszone - zgodność z modelem sprawdza skrypt tn4k_uart.py na PC)

Pamięć: GW1NSR-4C ma 180 kb pamięci blokowej (10 bloków), cały album (1437 x 320 b,
ok. 460 kb) się nie zmieści. Na płytce: blok knn_narrow (wąska pamięć, słowa 16 b),
piksele 4-bitowe (0-15), pierwsze N_ALBUM = 512 przykładów X_tr: 512 x 64 x 4 b = 128 kb.
Dokładność modelu z tym albumem: 96,39 % (pełny album, 5 bitów: 98,06 %).
Takty na zapytanie: 512 * 65 + 4 = 33 284, czyli ok. 1,2 ms przy 27 MHz.

Rdzeń wybiera parametr CORE (obsługa płytki, przełączniki, 7-seg i diody bez zmian):
    CORE = "narrow"  knn_narrow (wariant 0 z wąską pamięcią), 33 284 takty, 8 bloków BSRAM
    CORE = "v1"      knn_par z P = 1, BEATS = 2 (wariant v1: drzewo sumatorów, potok),
                     przykład w 2 taktach po 32 piksele; 512 * 2 + 7 = 1031 taktów
                     (ok. 38 us przy 27 MHz, 32x szybciej). Ten sam album i te same
                     piksele 4-bitowe, więc te same odpowiedzi.
                     Dlaczego nie 64 piksele naraz (BEATS = 1): blok BSRAM GW1NS-4 oddaje
                     najwyżej 18 b na takt (nextpnr składa tryb x36 z dwóch bloków), a przykład
                     to 218 b po usunięciu stałych zer -> 14 bloków z 10. Przy 2 kawałkach:
                     1024 słowa x ok. 110 b, bloki 1K x 18 b.

    py tn4k_hw.py       -> knn_tn4k.v      (do Gowin EDA razem z knn_tn4k.cst)
    py tn4k_hw.py v1    -> knn_tn4k_v1.v   (ten sam plik .cst)
"""

import sys
from pathlib import Path

from myhdl import block, always_seq, always_comb, Signal, ResetSignal, intbv, modbv, enum, instances

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python" / "myhdl_knn"))
from knn_narrow import knn_narrow, quantise4, pack_words, pack_query, PIX, cycles_per_query_narrow   # noqa: E402
from knn_ref import load_album, knn_argsort, pack             # noqa: E402
from knn_par import knn_par, cycles_per_query_par             # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from board_hw import uart_tx, uart_rx, SYNC                                    # noqa: E402

N_ALBUM = 512
N_QUERIES = 32
V1_BEATS = 2           # rdzeń v1 na płytce: przykład w 2 kawałkach po 32 piksele
# piksel z UART (0-16, większe obcinane do 16) -> 0-15, ten sam wzór co quantise4
QUANT_LUT = tuple(quantise4([min(v, 16)])[0] for v in range(32))
SEG_FONT = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F, 0x40, 0x00)  # 10 „-”, 11 pusto


def board_data(n_album=N_ALBUM, n_queries=N_QUERIES):
    """Album, zapytania, odpowiedzi modelu i prawdziwe etykiety - jedno źródło dla układu i testów."""
    X_tr, X_te, y_tr, y_te = load_album()
    X = [quantise4(x) for x in X_tr[:n_album]]
    y = y_tr[:n_album]
    qs = [quantise4(q) for q in X_te[:n_queries]]
    return dict(
        words=[w for x in X for w in pack_words(x)], labels=[int(l) for l in y],
        album=[pack(x, 4) for x in X],                    # 1 przykład = 1 słowo 256 b (rdzeń v1)
        queries=[pack_query(q) for q in qs],
        expected=[knn_argsort(X, y, q) for q in qs],
        truth=[int(t) for t in y_te[:n_queries]],
    )


@block
def rom_comb(addr, dout, CONTENT):
    """ROM czytany kombinacyjnie: zostaje w LUT-ach (pamięć blokowa jest zajęta przez album)."""
    @always_comb
    def read():
        dout.next = CONTENT[int(addr)]
    return read


@block
def knn_tn4k(clk, sw, seg, com, leds, uart_txd, uart_rxd, DATA, PIX_BITS=4, HEARTBEAT_BIT=24, CORE="narrow",
             CLK_HZ=27_000_000, BAUD=115_200, VID=None, BEATS=None):
    """VID (opcjonalnie, wersja z HDMI): słownik sygnałów, które układ wystawia dla obrazu:
    shown (0-11), cur, src (zapytanie z UART), hit_t, hit_m, busy, q (piksele policzonego zapytania).
    BEATS (tylko rdzeń v1): na ile taktów dzielony jest przykład; domyślnie V1_BEATS = 2.
    Wersja z HDMI używa 4, żeby zmieścić się w układzie (hdmi_hw.HDMI_V1_BEATS)."""
    beats = V1_BEATS if BEATS is None else BEATS
    WORD = PIX * PIX_BITS
    NQ = len(DATA["queries"])
    SEL_BITS = max(1, (NQ - 1).bit_length())

    # reset po włączeniu zasilania
    rst = ResetSignal(1, active=1, isasync=False)
    por = Signal(intbv(0, min=0, max=16))

    @always_seq(clk.posedge, reset=None)
    def power_on_reset():
        if por == 15:
            rst.next = 0
        else:
            por.next = por + 1

    # przełączniki: synchronizacja z zegarem (2 przerzutniki)
    sw_s1 = Signal(intbv(0)[8:])
    sw_s2 = Signal(intbv(0)[8:])

    @always_seq(clk.posedge, reset=None)
    def sync():
        sw_s1.next = sw
        sw_s2.next = sw_s1

    sel = Signal(intbv(0)[SEL_BITS:])

    @always_comb
    def selection():
        sel.next = sw_s2[SEL_BITS:]

    # ROM-y zapytań, odpowiedzi modelu i etykiet
    cur = Signal(intbv(0)[SEL_BITS:])
    q_word = Signal(intbv(0)[WORD:])
    exp_d = Signal(intbv(0)[4:])
    true_d = Signal(intbv(0)[4:])
    rom_q = rom_comb(cur, q_word, tuple(DATA["queries"]))
    rom_e = rom_comb(cur, exp_d, tuple(DATA["expected"]))
    rom_t = rom_comb(cur, true_d, tuple(DATA["truth"]))

    # UART: odbiór ramki 0xFF + 64 piksele -> q_rx (piksel 0 na najmłodszych bitach)
    DIV = max(4, round(CLK_HZ / BAUD))
    rx_data = Signal(intbv(0)[8:])
    rx_valid = Signal(bool(0))
    rx_inst = uart_rx(clk, rst, uart_rxd, rx_data, rx_valid, DIV)

    rx_q4 = Signal(intbv(0)[PIX_BITS:])
    rx_idx = Signal(intbv(0)[5:])

    @always_comb
    def rx_clip():
        if rx_data >= 32:
            rx_idx.next = 31
        else:
            rx_idx.next = rx_data[5:]

    rom_quant = rom_comb(rx_idx, rx_q4, QUANT_LUT)

    rx_sh = Signal(intbv(0)[WORD:])               # piksele w trakcie odbioru
    q_rx = Signal(intbv(0)[WORD:])                # ostatnia pełna ramka
    rx_npix = Signal(intbv(PIX, min=0, max=PIX + 1))   # PIX = czekam na 0xFF
    rx_pend = Signal(bool(0))                     # ramka czeka na policzenie
    rx_take = Signal(bool(0))                     # sterowanie przyjęło ramkę (1 takt)

    @always_seq(clk.posedge, reset=rst)
    def rx_frame():
        if rx_take:
            rx_pend.next = 0
        if rx_valid:
            if rx_data == SYNC:
                rx_npix.next = 0
            elif rx_npix != PIX:
                # nowy piksel na najstarsze bity; po 64 bajtach piksel 0 jest na najmłodszych
                rx_sh.next = (rx_sh >> PIX_BITS) | (rx_q4 << (WORD - PIX_BITS))
                if rx_npix == PIX - 1:
                    q_rx.next = (rx_sh >> PIX_BITS) | (rx_q4 << (WORD - PIX_BITS))
                    rx_pend.next = 1
                rx_npix.next = rx_npix + 1

    # wejście rdzenia: zapytanie z ROM (przyciski) albo z UART; rdzeń zapamiętuje je przy start
    src_uart = Signal(bool(0))
    q_core = Signal(intbv(0)[WORD:])

    @always_comb
    def query_mux():
        if src_uart:
            q_core.next = q_rx
        else:
            q_core.next = q_word

    # kNN
    start = Signal(bool(0))
    done = Signal(bool(0))
    digit = Signal(intbv(0)[4:])
    if CORE == "narrow":
        knn_inst = knn_narrow(clk, rst, start, q_core, done, digit, DATA["words"], DATA["labels"],
                              PIX_BITS)
    elif CORE == "v1":
        knn_inst = knn_par(clk, rst, start, q_core, done, digit, DATA["album"], DATA["labels"],
                           P=1, PIX_BITS=PIX_BITS, BEATS=beats)
    else:
        raise ValueError(f"nieznany rdzeń: {CORE}")

    # sterowanie: nowa ramka z UART albo nowy numer zapytania -> start; po done kolejny start
    t_st = enum("FIRST", "IDLE", "LOAD", "BUSY")
    st = Signal(t_st.FIRST)
    result = Signal(intbv(0)[4:])
    shown = Signal(intbv(11, min=0, max=12))
    hit_model = Signal(bool(0))
    hit_truth = Signal(bool(0))
    res_valid = Signal(bool(0))                   # 1 takt: nowy wynik w result

    @always_seq(clk.posedge, reset=rst)
    def control():
        start.next = 0
        res_valid.next = 0
        rx_take.next = 0
        if st == t_st.IDLE and rx_pend and not rx_take:
            src_uart.next = 1                     # q_rx stoi do następnej pełnej ramki
            rx_take.next = 1
            st.next = t_st.LOAD
        elif st == t_st.FIRST or (st == t_st.IDLE and sel != cur):
            cur.next = sel                        # ROM zapytań poda słowo w tym samym takcie
            src_uart.next = 0
            st.next = t_st.LOAD
        elif st == t_st.LOAD:                     # q_core już odpowiada nowemu zapytaniu
            start.next = 1
            shown.next = 10
            st.next = t_st.BUSY
        elif st == t_st.BUSY:
            if done:
                result.next = digit
                shown.next = digit
                hit_model.next = (digit == exp_d) and not src_uart
                hit_truth.next = (digit == true_d) and not src_uart
                res_valid.next = 1
                st.next = t_st.IDLE

    # UART: po każdym wyniku wyślij "<cyfra>\r\n" (3 bajty, ok. 0,26 ms przy 115200)
    tx_data = Signal(intbv(0)[8:])
    tx_send = Signal(bool(0))
    tx_busy = Signal(bool(0))
    tx_inst = uart_tx(clk, rst, uart_txd, tx_data, tx_send, tx_busy, DIV)

    msg_digit = Signal(intbv(0)[4:])
    msg_idx = Signal(intbv(3, min=0, max=4))      # następny bajt: 0 cyfra, 1 '\r', 2 '\n', 3 koniec
    msg_again = Signal(bool(0))                   # nowy wynik w trakcie wysyłania -> wyślij jeszcze raz

    @always_seq(clk.posedge, reset=rst)
    def sender():
        tx_send.next = 0
        if res_valid:
            msg_digit.next = result                # result już zawiera nowy wynik
            if msg_idx == 3 or msg_idx == 0:      # nic nie wysłano z tej linii: po prostu nowa cyfra
                msg_idx.next = 0
            else:
                msg_again.next = 1                # bieżąca linia dokończy się, potem nowa
        elif msg_idx != 3 and not tx_busy and not tx_send:
            if msg_idx == 0:
                tx_data.next = 0x30 + msg_digit
            elif msg_idx == 1:
                tx_data.next = 0x0D
            else:
                tx_data.next = 0x0A
            tx_send.next = 1
            if msg_idx == 2:
                if msg_again:
                    msg_again.next = 0
                    msg_idx.next = 0
                else:
                    msg_idx.next = 3
            else:
                msg_idx.next = msg_idx + 1

    # licznik do migania diodą
    beat = Signal(modbv(0)[HEARTBEAT_BIT + 1:])

    @always_seq(clk.posedge, reset=None)
    def heartbeat():
        beat.next = beat + 1

    pattern = Signal(intbv(0)[7:])
    rom_font = rom_comb(shown, pattern, SEG_FONT)

    @always_comb
    def outputs():
        if sw_s2[7]:
            seg.next = ~pattern
        else:
            seg.next = pattern
        com.next = sw_s2[6]
        leds.next = (int(hit_model) << 7) | (int(hit_truth) << 6) | (int(beat[HEARTBEAT_BIT]) << 5) \
            | (int(st == t_st.BUSY) << 4) | result

    if VID is not None:
        q_last = VID["q"]
        v_shown, v_cur, v_src = VID["shown"], VID["cur"], VID["src"]
        v_hit_t, v_hit_m, v_busy = VID["hit_t"], VID["hit_m"], VID["busy"]

        @always_seq(clk.posedge, reset=None)
        def vid_query():
            if st == t_st.LOAD:
                q_last.next = q_core              # obrazek zapytania, które właśnie rusza

        @always_comb
        def vid_out():
            v_shown.next = shown
            v_cur.next = cur
            v_src.next = src_uart
            v_hit_t.next = hit_truth
            v_hit_m.next = hit_model
            v_busy.next = st == t_st.BUSY

    return instances()


def tn4k_signals():
    clk = Signal(bool(0))
    sw = Signal(intbv(0)[8:])
    seg = Signal(intbv(0)[7:])
    com = Signal(bool(0))
    leds = Signal(intbv(0)[8:])
    uart_txd = Signal(bool(1))                    # linia UART w spoczynku = 1
    uart_rxd = Signal(bool(1))
    return clk, sw, seg, com, leds, uart_txd, uart_rxd


def cycles_per_query_core(n, core="narrow", beats=None):
    if core == "narrow":
        return cycles_per_query_narrow(n)
    return cycles_per_query_par(n, 1, V1_BEATS if beats is None else beats)


def convert(path=".", core="narrow"):
    name = "knn_tn4k" if core == "narrow" else f"knn_tn4k_{core}"
    inst = knn_tn4k(*tn4k_signals(), board_data(), CORE=core)
    inst.convert(hdl="Verilog", path=path, name=name, testbench=False,
                 initial_values=True)
    return name


if __name__ == "__main__":
    core = sys.argv[1] if len(sys.argv) > 1 else "narrow"
    print(f"zapisano {convert(str(Path(__file__).resolve().parent), core)}.v")
