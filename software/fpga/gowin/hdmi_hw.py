"""kNN na Tang Nano 4K z obrazem HDMI (640 x 480 @ 60 Hz, DVI).

Na płytce testowej piny HDMI (27-32, 34, 35) to te same piny co przyciski SW0..SW7,
więc w tej wersji przyciski płytki testowej NIE są używane (ani jako wejścia, ani wyjścia):
na tych pinach jest tylko HDMI. Zapytanie wybiera się przyciskami na samym module Tang Nano 4K:

    S1 (pin 14)  następne zapytanie (0 -> 1 -> ... -> 31 -> 0)
    S2 (pin 15)  poprzednie zapytanie
    UART         jak w knn_tn4k: RX pin 44 (ramka 0xFF + 64 piksele 0-16), TX pin 46 ('<cyfra>\\r\\n')

Obraz na monitorze (czarne tło):
    lewa strona   obrazek zapytania 8 x 8 powiększony (kratka 32 x 32 piksele, odcienie szarości)
    nad obrazkiem numer zapytania (00-31) albo "PC" dla zapytania z UART
    prawa strona  rozpoznana cyfra, duża (czcionka 5 x 7, kratka 32 piksele):
                  zielona = trafiona (zgodna z prawdziwą etykietą), czerwona = pomyłka,
                  biała = zapytanie z UART (etykieta nieznana), szara kreska = liczy
    7-seg i diody D0..D7 działają jak w knn_tn4k (polaryzacja wyświetlacza stała: SEG_INV, COM_LVL).

Podział: ten plik (MyHDL) -> knn_hdmi_core.v: kNN, przyciski, UART, generator obrazu, koder TMDS.
Ręcznie pisany knn_hdmi_top.v dokłada prymitywy Gowin: PLLVR (27 -> 126 MHz), CLKDIV /5
(25,2 MHz zegar piksela), OSER10 (10 bitów TMDS na takt piksela) i ELVDS_OBUF (pary różnicowe).

    py hdmi_hw.py        -> knn_hdmi_core.v     (rdzeń wariant 0, knn_narrow)        -> build_hdmi.bat
    py hdmi_hw.py v1     -> knn_hdmi_core_v1.v  (rdzeń v1, BEATS = 4)                -> build_hdmi_v1.bat
Oba pliki zawierają moduł o tej samej nazwie knn_hdmi_core (knn_hdmi_top.v jest wspólny),
więc do syntezy bierze się zawsze tylko jeden z nich.

Rdzeń v1 w wersji z HDMI dzieli przykład na 4 kawałki po 16 pikseli (HDMI_V1_BEATS = 4):
16 jednostek |a-b| zamiast 32. Przy BEATS = 2 (jak w knn_tn4k_v1) v1 + obraz zajmuje
ok. 98% komórek (LUT + ALU) i place and route się nie udaje. BEATS = 4: 512 * 4 + 7 = 2055
taktów (16x szybciej niż wariant 0), wynik identyczny.
"""

import sys
from pathlib import Path

from myhdl import block, always_seq, always_comb, Signal, intbv, modbv, concat, instances

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tn4k_hw import knn_tn4k, board_data, PIX   # noqa: E402

HDMI_V1_BEATS = 4                             # rdzeń v1 z HDMI: 4 kawałki po 16 pikseli

# ---------------------------------------------------------------- 640 x 480 @ 60 Hz (VGA)

H_VIS, H_FP, H_SYNC, H_BP = 640, 16, 96, 48
V_VIS, V_FP, V_SYNC, V_BP = 480, 10, 2, 33
H_TOT = H_VIS + H_FP + H_SYNC + H_BP        # 800
V_TOT = V_VIS + V_FP + V_SYNC + V_BP        # 525

# rozmieszczenie elementów
IMG_X, IMG_Y, CELL_SH = 48, 112, 5           # obrazek 8 x 8, kratka 32 px -> 256 x 256
BIG_X, BIG_Y, BIG_SH = 400, 128, 5           # cyfra 5 x 7, kratka 32 px -> 160 x 224
NUM_X, NUM_Y, NUM_SH = 48, 64, 2             # numer zapytania 2 znaki, kratka 4 px -> 20 x 28
NUM_GAP = 24                                 # odstęp między znakami numeru

# czcionka 5 x 7: wiersz = 5 bitów, bit 4 = lewa kolumna; 8 wierszy na znak (ostatni pusty)
GLYPHS = {
    0: "01110 10001 10011 10101 11001 10001 01110",
    1: "00100 01100 00100 00100 00100 00100 01110",
    2: "01110 10001 00001 00010 00100 01000 11111",
    3: "11111 00010 00100 00010 00001 10001 01110",
    4: "00010 00110 01010 10010 11111 00010 00010",
    5: "11111 10000 11110 00001 00001 10001 01110",
    6: "00110 01000 10000 11110 10001 10001 01110",
    7: "11111 00001 00010 00100 01000 01000 01000",
    8: "01110 10001 10001 01110 10001 10001 01110",
    9: "01110 10001 10001 01111 00001 00010 01100",
    10: "00000 00000 00000 11111 00000 00000 00000",   # „-” (liczy)
    11: "00000 00000 00000 00000 00000 00000 00000",   # pusto
    12: "11110 10001 10001 11110 10000 10000 10000",   # P
    13: "01111 10000 10000 10000 10000 10000 01111",   # C
}
G_DASH, G_BLANK, G_P, G_C = 10, 11, 12, 13
FONT = tuple(
    (int(GLYPHS[g].split()[r], 2) if r < 7 else 0) if g in GLYPHS else 0
    for g in range(16) for r in range(8)
)

BG_R, BG_G, BG_B = 0x08, 0x08, 0x10
TENS = tuple(i // 10 for i in range(32))
ONES = tuple(i % 10 for i in range(32))
WHITE_V = 0xF0
GRAY_V = 0x70
GREEN_R, GREEN_G, GREEN_B = 0x30, 0xE0, 0x50
RED_R, RED_G, RED_B = 0xF0, 0x30, 0x30

# ---------------------------------------------------------------- TMDS (DVI 1.0, kodowanie 8b/10b)

CTRL_TOKENS = (0b1101010100, 0b0010101011, 0b0101010100, 0b1010101011)   # c1c0 = 00, 01, 10, 11


def tmds_ref(data, c, de, cnt):
    """Model kodera TMDS: (słowo 10 b, nowy licznik nierównowagi). Bit 0 nadawany pierwszy."""
    if not de:
        return CTRL_TOKENS[c], 0
    d = [(data >> i) & 1 for i in range(8)]
    n1d = sum(d)
    use_xnor = n1d > 4 or (n1d == 4 and d[0] == 0)
    qm = [d[0]]
    for i in range(1, 8):
        qm.append(1 - (qm[i - 1] ^ d[i]) if use_xnor else qm[i - 1] ^ d[i])
    qm8 = 0 if use_xnor else 1
    qm_byte = sum(b << i for i, b in enumerate(qm))
    n1 = sum(qm)
    n0 = 8 - n1
    if cnt == 0 or n1 == n0:
        if qm8:
            out = (0 << 9) | (1 << 8) | qm_byte
            cnt += n1 - n0
        else:
            out = (1 << 9) | (0 << 8) | (~qm_byte & 0xFF)
            cnt += n0 - n1
    elif (cnt > 0 and n1 > n0) or (cnt < 0 and n0 > n1):
        out = (1 << 9) | (qm8 << 8) | (~qm_byte & 0xFF)
        cnt += 2 * qm8 + n0 - n1
    else:
        out = (0 << 9) | (qm8 << 8) | qm_byte
        cnt += -2 * (1 - qm8) + n1 - n0
    return out, cnt


def tmds_decode(word):
    """Dekoder (do testów): słowo 10 b -> ('d', bajt) albo ('c', c1c0)."""
    if word in CTRL_TOKENS:
        return "c", CTRL_TOKENS.index(word)
    b = word & 0xFF
    if word >> 9 & 1:
        b = ~b & 0xFF
    out = b & 1
    for i in range(1, 8):
        bit = ((b >> i) ^ (b >> (i - 1))) & 1
        if not (word >> 8 & 1):
            bit ^= 1
        out |= bit << i
    return "d", out


@block
def tmds_encoder(pclk, data, c, de, q):
    """Koder TMDS, 1 takt opóźnienia (rejestr na wyjściu). Arytmetyka na wąskich typach
    (licznik nierównowagi 6 b ze znakiem), żeby synteza nie robiła 32-bitowych sumatorów."""
    cnt = Signal(intbv(0, min=-32, max=32))

    @always_seq(pclk.posedge, reset=None)
    def enc():
        n1d = intbv(0, min=0, max=9)
        n1 = intbv(0, min=0, max=9)
        diff = intbv(0, min=-8, max=9)            # n1 - n0 słowa po XOR/XNOR
        qm = intbv(0)[8:]
        use_xnor = False
        if not de:
            if c == 0:
                q.next = CTRL_TOKENS[0]
            elif c == 1:
                q.next = CTRL_TOKENS[1]
            elif c == 2:
                q.next = CTRL_TOKENS[2]
            else:
                q.next = CTRL_TOKENS[3]
            cnt.next = 0
        else:
            for i in range(8):
                if data[i]:
                    n1d += 1
            use_xnor = n1d > 4 or (n1d == 4 and not data[0])
            qm[0] = data[0]
            for i in range(1, 8):
                if use_xnor:
                    qm[i] = not (qm[i - 1] ^ data[i])
                else:
                    qm[i] = qm[i - 1] ^ data[i]
            for i in range(8):
                if qm[i]:
                    n1 += 1
            diff[:] = 2 * n1 - 8
            if cnt == 0 or diff == 0:
                if not use_xnor:
                    q.next = (1 << 8) | qm
                    cnt.next = cnt + diff
                else:
                    q.next = (1 << 9) | (~qm & 0xFF)
                    cnt.next = cnt - diff
            elif (cnt > 0 and diff > 0) or (cnt < 0 and diff < 0):
                if use_xnor:
                    q.next = (1 << 9) | (~qm & 0xFF)
                    cnt.next = cnt - diff
                else:
                    q.next = (1 << 9) | (1 << 8) | (~qm & 0xFF)
                    cnt.next = cnt + 2 - diff
            else:
                if use_xnor:
                    q.next = qm
                    cnt.next = cnt - 2 + diff
                else:
                    q.next = (1 << 8) | qm
                    cnt.next = cnt + diff

    return enc


# ---------------------------------------------------------------- obraz

@block
def video_knn(pclk, shown, cur, src, hit_t, busy, q, tmds_r, tmds_g, tmds_b, QBITS=4):
    """Generator obrazu 640 x 480 + 3 kodery TMDS. Wejścia z domeny zegara 27 MHz
    zatrzaskiwane raz na ramkę (w wygaszaniu pionowym), więc obraz się nie rwie."""
    WORD = PIX * QBITS
    hx = Signal(intbv(0, min=0, max=H_TOT))
    vy = Signal(intbv(0, min=0, max=V_TOT))

    # wartości z drugiej domeny: 2 przerzutniki dla sygnałów sterujących, zatrzask na ramkę
    c1 = Signal(intbv(0)[9:])
    c2 = Signal(intbv(0)[9:])
    f_shown = Signal(intbv(11, min=0, max=12))
    f_cur = Signal(intbv(0)[5:])
    f_src = Signal(bool(0))
    f_hit = Signal(bool(0))
    f_busy = Signal(bool(0))
    f_q = Signal(intbv(0)[WORD:])

    @always_seq(pclk.posedge, reset=None)
    def cdc():
        c1.next = (int(busy) << 8) | (int(hit_t) << 7) | (int(src) << 6) | (int(cur[5:]) << 1)
        c2.next = c1
        if vy == V_VIS + 1 and hx == 0:            # wygaszanie pionowe: nowa ramka danych
            f_shown.next = shown
            f_cur.next = c2[6:1]
            f_src.next = c2[6]
            f_hit.next = c2[7]
            f_busy.next = c2[8]
            f_q.next = q

    # piksele obrazka idą wierszami: przed każdą linią ładujemy wiersz (8 pikseli = 32 b) do rejestru,
    # a co 32 piksele ekranu przesuwamy go o 4 b. Losowy wybór f_q >> (4 * idx) yosys zamienia
    # na przesuwnik 256 b (ok. 1500 LUT), a tak wystarcza mux 8:1 na 32 bitach.
    ROW_BITS = 8 * QBITS
    assert QBITS == 4, "wiersze obrazka w render() są wypisane dla 4 b/piksel"
    rowbuf = Signal(intbv(0)[ROW_BITS:])

    @always_seq(pclk.posedge, reset=None)
    def timing():
        if hx == H_TOT - 1:
            hx.next = 0
            if vy == V_TOT - 1:
                vy.next = 0
            else:
                vy.next = vy + 1
        else:
            hx.next = hx + 1

    # etap 1: kolor piksela (hx, vy) -> rejestry; etap 2: TMDS
    r = Signal(intbv(0)[8:])
    g = Signal(intbv(0)[8:])
    b = Signal(intbv(0)[8:])
    de = Signal(bool(0))
    ctl = Signal(intbv(0)[2:])                      # c1c0 kanału niebieskiego = vsync, hsync

    IMG_W = 8 << CELL_SH
    BIG_W, BIG_H = 5 << BIG_SH, 7 << BIG_SH
    NUM_W, NUM_H = 5 << NUM_SH, 7 << NUM_SH

    @always_seq(pclk.posedge, reset=None)
    def render():
        x = intbv(0)[10:]
        y = intbv(0)[10:]
        x[:] = hx
        y[:] = vy
        de.next = x < H_VIS and y < V_VIS
        hs = 1
        if x >= H_VIS + H_FP and x < H_VIS + H_FP + H_SYNC:          # synchronizacja ujemna
            hs = 0
        vs = 1
        if y >= V_VIS + V_FP and y < V_VIS + V_FP + V_SYNC:
            vs = 0
        ctl.next = (vs << 1) | hs

        rr = intbv(BG_R)[8:]
        gg = intbv(BG_G)[8:]
        bb = intbv(BG_B)[8:]
        # obrazek zapytania i ramka 4 px wokół
        in_rows = y >= IMG_Y and y < IMG_Y + IMG_W
        if in_rows and x == IMG_X - 1:
            cy = intbv(0)[3:]
            cy[:] = (y - IMG_Y) >> CELL_SH
            if cy == 0:                           # wiersz cy obrazka = bity [32 cy + 31 : 32 cy]
                rowbuf.next = f_q[32:0]
            elif cy == 1:
                rowbuf.next = f_q[64:32]
            elif cy == 2:
                rowbuf.next = f_q[96:64]
            elif cy == 3:
                rowbuf.next = f_q[128:96]
            elif cy == 4:
                rowbuf.next = f_q[160:128]
            elif cy == 5:
                rowbuf.next = f_q[192:160]
            elif cy == 6:
                rowbuf.next = f_q[224:192]
            else:
                rowbuf.next = f_q[256:224]
        elif in_rows and x >= IMG_X and x < IMG_X + IMG_W and ((x - IMG_X) & ((1 << CELL_SH) - 1)) == (1 << CELL_SH) - 1:
            rowbuf.next = rowbuf >> QBITS
        if in_rows and x >= IMG_X and x < IMG_X + IMG_W:
            v = intbv(0)[4:]
            v[:] = rowbuf[QBITS:]
            rr[:] = concat(v, v)                     # 0-15 -> 0-255 (v * 17)
            gg[:] = concat(v, v)
            bb[:] = concat(v, v)
        elif x >= IMG_X - 4 and x < IMG_X + IMG_W + 4 and y >= IMG_Y - 4 and y < IMG_Y + IMG_W + 4:
            rr[:] = GRAY_V
            gg[:] = GRAY_V
            bb[:] = GRAY_V

        # duża cyfra
        if x >= BIG_X and x < BIG_X + BIG_W and y >= BIG_Y and y < BIG_Y + BIG_H:
            col = intbv(0)[3:]
            row = intbv(0)[3:]
            col[:] = (x - BIG_X) >> BIG_SH
            row[:] = (y - BIG_Y) >> BIG_SH
            bits = FONT[concat(f_shown, row)]
            if (bits >> (4 - col)) & 1:
                if f_busy or f_shown == G_DASH:
                    rr[:] = GRAY_V
                    gg[:] = GRAY_V
                    bb[:] = GRAY_V
                elif f_src:
                    rr[:] = WHITE_V
                    gg[:] = WHITE_V
                    bb[:] = WHITE_V
                elif f_hit:
                    rr[:] = GREEN_R
                    gg[:] = GREEN_G
                    bb[:] = GREEN_B
                else:
                    rr[:] = RED_R
                    gg[:] = RED_G
                    bb[:] = RED_B

        # numer zapytania: dwa znaki
        if y >= NUM_Y and y < NUM_Y + NUM_H:
            row2 = intbv(0)[3:]
            col2 = intbv(0)[3:]
            gl = intbv(G_BLANK)[4:]
            row2[:] = (y - NUM_Y) >> NUM_SH
            if x >= NUM_X and x < NUM_X + NUM_W:
                col2[:] = (x - NUM_X) >> NUM_SH
                if f_src:
                    gl[:] = G_P
                else:
                    gl[:] = TENS[f_cur]
            elif x >= NUM_X + NUM_GAP and x < NUM_X + NUM_GAP + NUM_W:
                col2[:] = (x - NUM_X - NUM_GAP) >> NUM_SH
                if f_src:
                    gl[:] = G_C
                else:
                    gl[:] = ONES[f_cur]
            bits2 = FONT[concat(gl, row2)]
            if (bits2 >> (4 - col2)) & 1:
                rr[:] = WHITE_V
                gg[:] = WHITE_V
                bb[:] = WHITE_V

        r.next = rr
        g.next = gg
        b.next = bb

    zero = Signal(intbv(0)[2:])
    enc_b = tmds_encoder(pclk, b, ctl, de, tmds_b)                    # kanał 0: niebieski + hsync/vsync
    enc_g = tmds_encoder(pclk, g, zero, de, tmds_g)                   # kanał 1
    enc_r = tmds_encoder(pclk, r, zero, de, tmds_r)                   # kanał 2

    return instances()


# ---------------------------------------------------------------- przyciski S1/S2 na module

@block
def key_select(clk, key_n, sel, NQ=32, DEBOUNCE_BIT=18):
    """S1 (key_n[0]) = następne, S2 (key_n[1]) = poprzednie zapytanie. Aktywne 0.
    Próbkowanie co 2**DEBOUNCE_BIT taktów (ok. 9,7 ms przy 27 MHz) usuwa drgania styków."""
    k1 = Signal(intbv(3)[2:])
    k2 = Signal(intbv(3)[2:])
    k_now = Signal(intbv(3)[2:])
    tick = Signal(modbv(0)[DEBOUNCE_BIT:])
    idx = Signal(intbv(0, min=0, max=NQ))

    @always_seq(clk.posedge, reset=None)
    def logic():
        k1.next = key_n
        k2.next = k1
        tick.next = tick + 1
        if tick == 0:
            k_now.next = k2
            if k_now[0] and not k2[0]:            # S1 wciśnięty
                if idx == NQ - 1:
                    idx.next = 0
                else:
                    idx.next = idx + 1
            elif k_now[1] and not k2[1]:          # S2 wciśnięty
                if idx == 0:
                    idx.next = NQ - 1
                else:
                    idx.next = idx - 1

    @always_comb
    def out():
        sel.next = idx

    return instances()


# ---------------------------------------------------------------- całość (bez prymitywów Gowin)

@block
def knn_hdmi_core(clk, pclk, key_n, seg, com, leds, uart_txd, uart_rxd, tmds_r, tmds_g, tmds_b,
                  DATA, CORE="narrow", SEG_INV=0, COM_LVL=0, HEARTBEAT_BIT=24, DEBOUNCE_BIT=18,
                  CLK_HZ=27_000_000, BAUD=115_200, BEATS=HDMI_V1_BEATS):
    NQ = len(DATA["queries"])
    WORD = PIX * 4
    sel = Signal(intbv(0, min=0, max=NQ))
    sw = Signal(intbv(0)[8:])                     # wewnętrzne „przełączniki” dla knn_tn4k

    keys = key_select(clk, key_n, sel, NQ, DEBOUNCE_BIT)

    @always_comb
    def sw_word():
        sw.next = (SEG_INV << 7) | (COM_LVL << 6) | sel

    vid = dict(shown=Signal(intbv(11, min=0, max=12)), cur=Signal(intbv(0)[5:]),
               src=Signal(bool(0)), hit_t=Signal(bool(0)), hit_m=Signal(bool(0)),
               busy=Signal(bool(0)), q=Signal(intbv(0)[WORD:]))
    board = knn_tn4k(clk, sw, seg, com, leds, uart_txd, uart_rxd, DATA, HEARTBEAT_BIT=HEARTBEAT_BIT,
                     CORE=CORE, CLK_HZ=CLK_HZ, BAUD=BAUD, VID=vid, BEATS=BEATS)
    video = video_knn(pclk, vid["shown"], vid["cur"], vid["src"], vid["hit_t"], vid["busy"], vid["q"],
                      tmds_r, tmds_g, tmds_b)
    return instances()


def hdmi_signals():
    clk = Signal(bool(0))
    pclk = Signal(bool(0))
    key_n = Signal(intbv(3)[2:])
    seg = Signal(intbv(0)[7:])
    com = Signal(bool(0))
    leds = Signal(intbv(0)[8:])
    txd = Signal(bool(1))
    rxd = Signal(bool(1))
    tr, tg, tb = (Signal(intbv(0)[10:]) for _ in range(3))
    return clk, pclk, key_n, seg, com, leds, txd, rxd, tr, tg, tb


def convert(path=".", core="narrow"):
    """Zapisuje knn_hdmi_core.v (wariant 0) albo knn_hdmi_core_v1.v (v1); moduł zawsze knn_hdmi_core."""
    import tempfile
    inst = knn_hdmi_core(*hdmi_signals(), board_data(), CORE=core)
    out = Path(path) / ("knn_hdmi_core.v" if core == "narrow" else f"knn_hdmi_core_{core}.v")
    with tempfile.TemporaryDirectory() as tmp:
        inst.convert(hdl="Verilog", path=tmp, name="knn_hdmi_core", testbench=False, initial_values=True)
        text = (Path(tmp) / "knn_hdmi_core.v").read_text()
        lines = text.split("\n", 1)
        if lines[0].startswith("// File:"):          # nagłówek MyHDL wskazywałby katalog tymczasowy
            text = f"// File: {out.name}\n" + lines[1]
        out.write_text(text)
    return out


if __name__ == "__main__":
    core = sys.argv[1] if len(sys.argv) > 1 else "narrow"
    if core not in ("narrow", "v1"):
        sys.exit("użycie: py hdmi_hw.py [v1]")
    out = convert(str(Path(__file__).resolve().parent), core)
    print(f"zapisano {out.name} (rdzeń {core})")
