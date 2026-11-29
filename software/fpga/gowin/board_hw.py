"""Układ na płytkę Gowin (bez procesora): UART + kNN + wyświetlacz 7-seg + diody.

Protokół UART (8N1, domyślnie 115200 bodów):
    PC -> FPGA:  0xFF (początek ramki), potem 64 bajty pikseli 0-16 (wiersz po wierszu)
    FPGA -> PC:  1 bajt: znak ASCII '0'..'9' z rozpoznaną cyfrą
Bajt 0xFF w dowolnym miejscu zaczyna ramkę od nowa, więc zgubiony bajt nie
rozsynchronizuje kolejnych zapytań. Piksele > 31 są obcinane do 5 bitów.

Wyjścia:
    seg[7:0]   segmenty a..g + kropka (seg[0] = a, ..., seg[6] = g, seg[7] = dp)
    dig[N-1:0] wybór cyfr wyświetlacza; świeci tylko cyfra 0 (bez multipleksowania)
    leds[N-1:0]  leds[3:0] = cyfra binarnie, leds[4] = liczy, leds[5] = odebrano ramkę
Polaryzacje (aktywne 0 czy 1) ustawia się parametrami - zależą od płytki.

Konwersja:  py board_hw.py   -> knn_top.v
"""

import sys
from pathlib import Path

from myhdl import (block, always_seq, always_comb, Signal, ResetSignal, intbv,
                   enum, instances)

# blok knn i model z software/python/myhdl_knn
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python" / "myhdl_knn"))
from knn_hw import knn, PIX          # noqa: E402

SYNC = 0xFF                           # bajt początku ramki

# wzory segmentów a..g (bit 0 = a) dla 0-9; 10 = kreska „-” (liczy), 11 = pusto
SEG_FONT = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F, 0x40, 0x00)


# ---------------------------------------------------------------- UART

@block
def uart_rx(clk, rst, rx, data, valid, DIV):
    """Odbiornik 8N1. DIV = takty zegara na bit. valid = 1 przez jeden takt z nowym bajtem."""
    t_st = enum("IDLE", "START", "BITS", "STOP")
    st = Signal(t_st.IDLE)
    rx_s1 = Signal(bool(1))
    rx_s2 = Signal(bool(1))                     # synchronizacja wejścia z zegarem
    cnt = Signal(intbv(0, min=0, max=DIV + 1))
    nbit = Signal(intbv(0, min=0, max=8))
    sh = Signal(intbv(0)[8:])

    @always_seq(clk.posedge, reset=rst)
    def logic():
        rx_s1.next = rx
        rx_s2.next = rx_s1
        valid.next = 0
        if st == t_st.IDLE:
            if not rx_s2:                       # zbocze opadające = bit startu
                cnt.next = DIV // 2
                st.next = t_st.START
        elif st == t_st.START:
            if cnt == 0:                        # środek bitu startu
                if not rx_s2:
                    cnt.next = DIV - 1
                    nbit.next = 0
                    st.next = t_st.BITS
                else:
                    st.next = t_st.IDLE         # zakłócenie, nie start
            else:
                cnt.next = cnt - 1
        elif st == t_st.BITS:
            if cnt == 0:                        # środek bitu danych, LSB pierwszy
                sh.next = (rx_s2 << 7) | (sh >> 1)
                cnt.next = DIV - 1
                if nbit == 7:
                    st.next = t_st.STOP
                else:
                    nbit.next = nbit + 1
            else:
                cnt.next = cnt - 1
        elif st == t_st.STOP:
            if cnt == 0:
                if rx_s2:                       # poprawny bit stopu
                    data.next = sh
                    valid.next = 1
                st.next = t_st.IDLE
            else:
                cnt.next = cnt - 1

    return logic


@block
def uart_tx(clk, rst, tx, data, send, busy, DIV):
    """Nadajnik 8N1: send = 1 przez takt (gdy busy = 0) wysyła data."""
    frame = Signal(intbv(0x3FF)[10:])           # stop(1) + 8 bitów + start(0), LSB pierwszy
    cnt = Signal(intbv(0, min=0, max=DIV + 1))
    nbit = Signal(intbv(0, min=0, max=11))

    @always_seq(clk.posedge, reset=rst)
    def logic():
        if not busy:
            tx.next = 1
            if send:
                frame.next = (1 << 9) | (data << 1)
                cnt.next = DIV - 1
                nbit.next = 0
                busy.next = 1
                tx.next = 0                     # bit startu
        else:
            if cnt == 0:
                if nbit == 9:
                    busy.next = 0
                    tx.next = 1
                else:
                    tx.next = frame[int(nbit) + 1]
                    nbit.next = nbit + 1
                    cnt.next = DIV - 1
            else:
                cnt.next = cnt - 1

    return logic


# ---------------------------------------------------------------- płytka

@block
def knn_top(clk, uart_rx_pin, uart_tx_pin, seg, dig, leds, ALBUM, LABELS,
            CLK_HZ=27_000_000, BAUD=115_200, PIX_BITS=5,
            SEG_ACTIVE_LOW=True, DIG_ACTIVE_LOW=True, LED_ACTIVE_LOW=True):
    DIV = max(4, round(CLK_HZ / BAUD))
    WORD = PIX * PIX_BITS
    N_LED = len(leds)
    N_DIG = len(dig)

    # reset po włączeniu zasilania: 16 taktów
    rst = ResetSignal(1, active=1, isasync=False)
    por = Signal(intbv(0, min=0, max=16))

    @always_seq(clk.posedge, reset=None)
    def power_on_reset():
        if por == 15:
            rst.next = 0
        else:
            por.next = por + 1

    # UART
    rx_data = Signal(intbv(0)[8:])
    rx_valid = Signal(bool(0))
    tx_data = Signal(intbv(0)[8:])
    tx_send = Signal(bool(0))
    tx_busy = Signal(bool(0))
    rx_inst = uart_rx(clk, rst, uart_rx_pin, rx_data, rx_valid, DIV)
    tx_inst = uart_tx(clk, rst, uart_tx_pin, tx_data, tx_send, tx_busy, DIV)

    # kNN
    start = Signal(bool(0))
    query = Signal(intbv(0)[WORD:])
    done = Signal(bool(0))
    digit = Signal(intbv(0)[4:])
    knn_inst = knn(clk, rst, start, query, done, digit, ALBUM, LABELS, PIX_BITS)

    # odbiór ramki -> start -> wynik -> UART i wyświetlacz
    t_st = enum("WAIT_SYNC", "PIXELS", "BUSY")
    st = Signal(t_st.WAIT_SYNC)
    npix = Signal(intbv(0, min=0, max=PIX + 1))
    shown = Signal(intbv(11, min=0, max=12))      # co pokazuje 7-seg (11 = pusto na start)
    result = Signal(intbv(0)[4:])
    got_frame = Signal(bool(0))

    @always_seq(clk.posedge, reset=rst)
    def control():
        start.next = 0
        tx_send.next = 0
        if rx_valid and rx_data == SYNC and st != t_st.BUSY:
            npix.next = 0
            st.next = t_st.PIXELS
        elif st == t_st.PIXELS:
            if rx_valid:
                # nowy piksel na najstarsze bity; po 64 bajtach piksel 0 jest na najmłodszych
                query.next = (query >> PIX_BITS) | (rx_data[PIX_BITS:] << (WORD - PIX_BITS))
                if npix == PIX - 1:
                    start.next = 1
                    shown.next = 10               # „-” w trakcie liczenia
                    got_frame.next = not got_frame
                    st.next = t_st.BUSY
                else:
                    npix.next = npix + 1
        elif st == t_st.BUSY:
            if done:
                result.next = digit
                shown.next = digit
                tx_data.next = 0x30 + digit       # ASCII '0'..'9'
                tx_send.next = 1
                st.next = t_st.WAIT_SYNC

    @always_comb
    def outputs():
        pattern = SEG_FONT[int(shown)]
        if SEG_ACTIVE_LOW:
            seg.next = ~pattern & 0xFF
        else:
            seg.next = pattern
        # tylko cyfra 0 świeci
        if DIG_ACTIVE_LOW:
            dig.next = (2 ** N_DIG - 1) ^ 1
        else:
            dig.next = 1

    led_val = Signal(intbv(0)[N_LED:])

    @always_comb
    def leds_value():
        v = int(result) & 0xF
        if N_LED > 4 and st == t_st.BUSY:
            v = v | 0x10
        if N_LED > 5 and got_frame:
            v = v | 0x20
        led_val.next = v & (2 ** N_LED - 1)

    @always_comb
    def leds_out():
        if LED_ACTIVE_LOW:
            leds.next = ~led_val
        else:
            leds.next = led_val

    return instances()


def board_signals(n_led=6, n_dig=4):
    from myhdl import Signal as S
    clk = S(bool(0))
    rx = S(bool(1))
    tx = S(bool(1))
    seg = S(intbv(0)[8:])
    dig = S(intbv(0)[n_dig:])
    leds = S(intbv(0)[n_led:])
    return clk, rx, tx, seg, dig, leds


def convert(path=".", n_led=6, n_dig=4, n=None, **params):
    from knn_ref import load_album, pack
    X_tr, _, y_tr, _ = load_album()
    album = [pack(x) for x in X_tr[:n]]
    labels = [int(l) for l in y_tr[:n]]
    inst = knn_top(*board_signals(n_led, n_dig), album, labels, **params)
    inst.convert(hdl="Verilog", path=path, name="knn_top", testbench=False,
                 initial_values=True)          # wartości startowe rejestrów (reset po włączeniu)


if __name__ == "__main__":
    convert(str(Path(__file__).resolve().parent))
    print("zapisano knn_top.v")
