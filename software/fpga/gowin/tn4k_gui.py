"""Okno pokazu: rysujesz cyfrę, płytka FPGA ją rozpoznaje, obok wynik tego samego kNN w Pythonie.

Uruchamiane z tn4k_uart.py:
    py tn4k_uart.py COM5 --rysuj        # z płytką (UART)
    py tn4k_uart.py demo --rysuj        # bez płytki: tylko wynik Pythona (podgląd okna)

Rysowanie i przeliczenie na 8 x 8 (0-15) to ten sam raster co w bibliotece cyfra8x8.
Do płytki idzie ramka 0xFF + 64 piksele 0-16; płytka skaluje je do 4 bitów (quantise4),
Python liczy na tym samym albumie (512 x 4 b), więc obie odpowiedzi mają być identyczne.
"""

import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from cyfra8x8 import _Raster, GRID_SIZE, RASTER_SIZE

# kolory
BG = "#eef1f5"
CARD = "#ffffff"
BORDER = "#d9dee6"
TEXT = "#1d2430"
MUTED = "#6b7585"
ACCENT = "#2f6fdb"
ACCENT_DARK = "#2459b5"
OK = "#1f9d55"
OK_BG = "#e3f5ea"
BAD = "#d64545"
BAD_BG = "#fbe6e6"
NEUTRAL_BG = "#eef1f5"
INK = "#1d2430"

DRAW = 336                     # pole rysowania (px), wielokrotność 8
CELL = DRAW // GRID_SIZE
PREVIEW = 168                  # podgląd 8 x 8 tego, co idzie do płytki
THUMB = 72                     # miniatury sąsiadów


def _family(root):
    have = set(tkfont.families(root))
    for f in ("Segoe UI", "Inter", "Helvetica Neue", "Ubuntu", "DejaVu Sans", "Helvetica", "Arial"):
        if f in have:
            return f
    return "TkDefaultFont"


class Card(tk.Frame):
    def __init__(self, master, title, subtitle=None, **kw):
        super().__init__(master, bg=CARD, highlightbackground=BORDER, highlightthickness=1, **kw)
        f = master.winfo_toplevel().fonts
        head = tk.Frame(self, bg=CARD)
        head.pack(fill="x", padx=16, pady=(14, 6))
        tk.Label(head, text=title, bg=CARD, fg=TEXT, font=f["h2"]).pack(anchor="w")
        if subtitle:
            tk.Label(head, text=subtitle, bg=CARD, fg=MUTED, font=f["small"]).pack(anchor="w")
        self.body = tk.Frame(self, bg=CARD)
        self.body.pack(fill="both", expand=True, padx=16, pady=(0, 14))


class FlatButton(tk.Label):
    """Prosty, płaski przycisk (wygląda tak samo na Windows i Linuksie)."""

    def __init__(self, master, text, command, primary=True, **kw):
        f = master.winfo_toplevel().fonts
        self._bg = ACCENT if primary else CARD
        self._hover = ACCENT_DARK if primary else NEUTRAL_BG
        fg = "#ffffff" if primary else TEXT
        super().__init__(master, text=text, bg=self._bg, fg=fg, font=f["button"], padx=18, pady=9,
                         cursor="hand2", highlightbackground=BORDER,
                         highlightthickness=0 if primary else 1, **kw)
        self._cmd = command
        self.bind("<Button-1>", lambda _e: self._cmd())
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))


class KnnApp(tk.Tk):
    def __init__(self, model, ser=None, port=None, classify=None, pad_to_pixels=None):
        super().__init__()
        self.model, self.ser, self.port = model, ser, port
        self.classify, self.pad_to_pixels = classify, pad_to_pixels
        self.title("kNN na FPGA: rozpoznawanie cyfr 8×8")
        self.configure(bg=BG)
        self.resizable(False, False)
        fam = _family(self)
        self.fonts = {
            "h1": (fam, 17, "bold"), "h2": (fam, 12, "bold"), "body": (fam, 10),
            "small": (fam, 9), "button": (fam, 10, "bold"), "big": (fam, 84, "bold"),
            "mid": (fam, 20, "bold"), "badge": (fam, 11, "bold"),
        }
        st = ttk.Style(self)
        if "clam" in st.theme_names():
            st.theme_use("clam")
        st.configure("Card.TCheckbutton", background=CARD, foreground=MUTED, font=self.fonts["small"])
        st.map("Card.TCheckbutton", background=[("active", CARD)])
        st.configure("Card.Horizontal.TScale", background=CARD, troughcolor=NEUTRAL_BG,
                     bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD)
        self.raster = _Raster()
        self.point = None
        self.brush = 1.0
        self._build()
        self._reset_results()
        self.bind("<Return>", lambda _e: self.send())
        self.bind("<KP_Enter>", lambda _e: self.send())
        self.bind("<Delete>", lambda _e: self.clear())
        self.bind("<BackSpace>", lambda _e: self.clear())
        self.bind("<Escape>", lambda _e: self.destroy())

    # ------------------------------------------------------------------ układ
    def _build(self):
        f = self.fonts
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=20, pady=(16, 8))
        tk.Label(top, text="kNN na FPGA · rozpoznawanie cyfr 8×8", bg=BG, fg=TEXT, font=f["h1"]).pack(anchor="w")
        conn = f"płytka: {self.port}, 115200 bodów" if self.ser else "bez płytki (tryb demo)"
        tk.Label(top, text=f"Tang Nano 4K · album 512 wzorców × 4 b · k = 3, odległość L1 · {conn}",
                 bg=BG, fg=MUTED, font=f["small"]).pack(anchor="w")

        main = tk.Frame(self, bg=BG)
        main.pack(padx=20, pady=(4, 8))

        # lewa kolumna: rysowanie
        left = Card(main, "Rysunek", "lewy przycisk myszy · Enter = wyślij · Delete = wyczyść")
        left.grid(row=0, column=0, sticky="ns")
        self.canvas = tk.Canvas(left.body, width=DRAW, height=DRAW, bg="#ffffff", highlightthickness=1,
                                highlightbackground=BORDER, cursor="crosshair")
        self.canvas.pack()
        for i in range(1, GRID_SIZE):
            p = i * CELL
            self.canvas.create_line(p, 0, p, DRAW, fill="#edf0f4", tags="grid")
            self.canvas.create_line(0, p, DRAW, p, fill="#edf0f4", tags="grid")
        self.canvas.bind("<ButtonPress-1>", self._down)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", self._up)

        tools = tk.Frame(left.body, bg=CARD)
        tools.pack(fill="x", pady=(12, 0))
        tk.Label(tools, text="Grubość", bg=CARD, fg=MUTED, font=f["small"]).pack(side="left")
        self.brush_var = tk.DoubleVar(self, 1.0)
        ttk.Scale(tools, from_=0.5, to=2.0, orient="horizontal", variable=self.brush_var, length=100,
                  style="Card.Horizontal.TScale").pack(side="left", padx=(6, 0))
        FlatButton(tools, "Wyślij do FPGA", self.send).pack(side="right")
        FlatButton(tools, "Wyczyść", self.clear, primary=False).pack(side="right", padx=8)
        self.auto = tk.BooleanVar(self, True)
        ttk.Checkbutton(left.body, text="wysyłaj automatycznie po każdym pociągnięciu", variable=self.auto,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(8, 0))

        # środkowa kolumna: co idzie do płytki
        mid = Card(main, "Wejście układu", "64 piksele 0–15 (4 b)")
        mid.grid(row=0, column=1, sticky="ns", padx=14)
        self.preview = tk.Canvas(mid.body, width=PREVIEW, height=PREVIEW, bg="#ffffff",
                                 highlightthickness=1, highlightbackground=BORDER)
        self.preview.pack()
        c = PREVIEW // GRID_SIZE
        self.pcells = [[self.preview.create_rectangle(x * c, y * c, (x + 1) * c, (y + 1) * c,
                                                      outline="#e6e9ee", fill="#ffffff")
                        for x in range(GRID_SIZE)] for y in range(GRID_SIZE)]
        tk.Label(mid.body, text="3 najbliższe wzorce (Python)", bg=CARD, fg=TEXT,
                 font=f["h2"]).pack(anchor="w", pady=(18, 6))
        self.nb_frame = tk.Frame(mid.body, bg=CARD)
        self.nb_frame.pack(anchor="w")
        self.nb = []
        for k in range(3):
            col = tk.Frame(self.nb_frame, bg=CARD)
            col.grid(row=0, column=k, padx=(0 if k == 0 else 8, 0))
            cv = tk.Canvas(col, width=THUMB, height=THUMB, bg="#ffffff", highlightthickness=1,
                           highlightbackground=BORDER)
            cv.pack()
            lab = tk.Label(col, text="", bg=CARD, fg=TEXT, font=f["badge"])
            lab.pack()
            dist = tk.Label(col, text="", bg=CARD, fg=MUTED, font=f["small"])
            dist.pack()
            self.nb.append((cv, lab, dist))

        # prawa kolumna: wyniki
        right = tk.Frame(main, bg=BG)
        right.grid(row=0, column=2, sticky="ns")
        res = tk.Frame(right, bg=BG)
        res.pack(fill="x")
        fpga = Card(res, "FPGA", "Tang Nano 4K, przez UART")
        fpga.grid(row=0, column=0, sticky="nsew")
        py = Card(res, "Python", "ten sam kNN (model płytki)")
        py.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        self.fpga_digit = tk.Label(fpga.body, text="–", bg=CARD, fg=MUTED, font=f["big"], width=2)
        self.fpga_digit.pack()
        self.fpga_note = tk.Label(fpga.body, text="", bg=CARD, fg=MUTED, font=f["small"])
        self.fpga_note.pack()
        self.py_digit = tk.Label(py.body, text="–", bg=CARD, fg=MUTED, font=f["big"], width=2)
        self.py_digit.pack()
        self.py_note = tk.Label(py.body, text="", bg=CARD, fg=MUTED, font=f["small"])
        self.py_note.pack()

        self.badge = tk.Label(right, text="", bg=NEUTRAL_BG, fg=MUTED, font=f["badge"], pady=10)
        self.badge.pack(fill="x", pady=(12, 0))

        extra = Card(right, "Dla porównania")
        extra.pack(fill="x", pady=(12, 0))
        self.full_lbl = tk.Label(extra.body, text="", bg=CARD, fg=TEXT, font=f["body"], justify="left")
        self.full_lbl.pack(anchor="w")
        self.votes_lbl = tk.Label(extra.body, text="", bg=CARD, fg=MUTED, font=f["small"], justify="left")
        self.votes_lbl.pack(anchor="w", pady=(4, 0))

        self.status = tk.Label(self, text="", bg=BG, fg=MUTED, font=f["small"], anchor="w")
        self.status.pack(fill="x", padx=22, pady=(0, 12))

    # ------------------------------------------------------------------ rysowanie
    def _down(self, e):
        self.point = None
        self._paint(e.x, e.y)

    def _move(self, e):
        if self.point is not None:
            self._paint(e.x, e.y)

    def _up(self, e):
        if self.point is not None:
            self._paint(e.x, e.y)
            self.point = None
            if self.auto.get():
                self.send()

    def _paint(self, x, y):
        x = min(max(x, 0), DRAW - 1)
        y = min(max(y, 0), DRAW - 1)
        start = self.point if self.point is not None else (x, y)
        r = self.brush_var.get() * CELL / 2
        if start != (x, y):
            self.canvas.create_line(*start, x, y, width=2 * r, capstyle="round", fill=INK, tags="ink")
        else:
            self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=INK, outline="", tags="ink")
        s = RASTER_SIZE / DRAW
        self.raster.paint((start[0] * s, start[1] * s), (x * s, y * s), r * s)
        self.point = (x, y)
        self._update_preview()

    def _matrix(self):
        return [v for row in self.raster.snapshot() for v in row]

    def _update_preview(self):
        m = self._matrix()
        for i, v in enumerate(m):
            g = 255 - 17 * v
            self.preview.itemconfigure(self.pcells[i // 8][i % 8], fill=f"#{g:02x}{g:02x}{g:02x}")

    def clear(self):
        self.raster.clear()
        self.canvas.delete("ink")
        self.point = None
        self._update_preview()
        self._reset_results()

    # ------------------------------------------------------------------ wyniki
    def _reset_results(self):
        self.fpga_digit.configure(text="–", fg=MUTED)
        self.py_digit.configure(text="–", fg=MUTED)
        self.fpga_note.configure(text="")
        self.py_note.configure(text="")
        self.badge.configure(text="Narysuj cyfrę", bg=NEUTRAL_BG, fg=MUTED)
        self.full_lbl.configure(text="Pełny model (1437 wzorców × 5 b): –")
        self.votes_lbl.configure(text="")
        for cv, lab, dist in self.nb:
            cv.delete("all")
            lab.configure(text="")
            dist.configure(text="")
        self.status.configure(text="Gotowe." if self.ser else "Tryb demo: wynik tylko z Pythona.")

    def _draw_thumb(self, cv, pixels):
        cv.delete("all")
        c = THUMB / GRID_SIZE
        for i, v in enumerate(pixels):
            g = 255 - 17 * int(v)
            x, y = (i % 8) * c, (i // 8) * c
            cv.create_rectangle(x, y, x + c, y + c, outline="", fill=f"#{g:02x}{g:02x}{g:02x}")

    def send(self):
        pad = self._matrix()
        if not any(pad):
            self.badge.configure(text="Pusty rysunek: najpierw narysuj cyfrę", bg=NEUTRAL_BG, fg=MUTED)
            return
        x = self.pad_to_pixels(pad)

        # Python
        want = self.model.board(x)
        nbs = self.model.neighbours(x)
        self.py_digit.configure(text=str(want), fg=TEXT)
        self.py_note.configure(text="album 512 × 4 b")
        for (cv, lab, dist), (pix, label, d) in zip(self.nb, nbs):
            self._draw_thumb(cv, pix)
            lab.configure(text=str(label))
            dist.configure(text=f"L1 = {d}")
        votes = ", ".join(str(label) for _, label, _ in nbs)
        self.votes_lbl.configure(text=f"Głosy sąsiadów: {votes} → {want}")
        self.full_lbl.configure(text=f"Pełny model (1437 wzorców × 5 b): {self.model.full(x)}")

        # FPGA
        if self.ser is None:
            self.fpga_digit.configure(text="–", fg=MUTED)
            self.fpga_note.configure(text="brak płytki")
            self.badge.configure(text="Tryb demo: tylko Python", bg=NEUTRAL_BG, fg=MUTED)
            return
        t0 = time.perf_counter()
        try:
            got = self.classify(self.ser, x)
        except Exception as error:                 # brak odpowiedzi, port, przewody
            self.fpga_digit.configure(text="?", fg=BAD)
            self.fpga_note.configure(text="brak odpowiedzi")
            self.badge.configure(text="Płytka nie odpowiedziała", bg=BAD_BG, fg=BAD)
            self.status.configure(text=f"Błąd: {error}")
            return
        ms = (time.perf_counter() - t0) * 1000
        same = got == want
        color = OK if same else BAD
        self.fpga_digit.configure(text=str(got), fg=color)
        self.py_digit.configure(fg=color)
        self.fpga_note.configure(text=f"odpowiedź po {ms:.0f} ms")
        if same:
            self.badge.configure(text="✓  FPGA = Python (zgodne bit w bit)", bg=OK_BG, fg=OK)
        else:
            self.badge.configure(text=f"✗  Różnica: FPGA {got}, Python {want}", bg=BAD_BG, fg=BAD)
        self.status.configure(text=f"Wysłano 65 bajtów (0xFF + 64 piksele), odpowiedź „{got}”.")


def run_gui(model, ser, port, classify, pad_to_pixels):
    app = KnnApp(model, ser, port, classify, pad_to_pixels)
    app.mainloop()
