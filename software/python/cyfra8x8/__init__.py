"""Pole do rysowania cyfr w Tkinter z wyjściem 8×8, 0–15."""

from __future__ import annotations

import argparse
import math
import operator
import os
import tempfile
from pathlib import Path
from typing import Callable, Sequence

try:
    import tkinter as tk
    from tkinter import filedialog, font, ttk
except ImportError as error:
    raise ImportError(
        "Tkinter jest wymagany do uruchomienia Cyfry 8×8. "
        "Sprawdź instalację poleceniem python -m tkinter."
    ) from error

GRID_SIZE = 8
MAX_VALUE = 15
SAMPLES_PER_CELL = 32
RASTER_SIZE = GRID_SIZE * SAMPLES_PER_CELL
Matrix = tuple[tuple[int, ...], ...]
MatrixCallback = Callable[[Matrix], None]

__all__ = ["DigitPad", "Matrix", "draw_digit", "save_matrix"]


def _output_path(path: str | os.PathLike[str]) -> Path:
    path = Path(path).expanduser()
    if path.suffix.lower() not in {".csv", ".mem"}:
        raise ValueError("Plik wyjściowy musi mieć rozszerzenie .csv lub .mem.")
    return path


def save_matrix(matrix: Sequence[Sequence[int]], path: str | os.PathLike[str]) -> Path:
    """Zapisz macierz jako CSV albo MEM, w zależności od rozszerzenia ścieżki."""
    destination = _output_path(path)
    rows = tuple(tuple(operator.index(value) for value in row) for row in matrix)
    if len(rows) != GRID_SIZE or any(len(row) != GRID_SIZE for row in rows):
        raise ValueError("Macierz musi mieć 8 wierszy i 8 kolumn.")
    if any(not 0 <= value <= MAX_VALUE for row in rows for value in row):
        raise ValueError("Każda wartość macierzy musi mieścić się w zakresie 0–15.")

    if destination.suffix.lower() == ".mem":
        contents = "\n".join(f"{value:X}" for row in rows for value in row) + "\n"
    else:
        contents = "\n".join(",".join(map(str, row)) for row in rows) + "\n"

    # Czytelnik pliku widzi cały poprzedni albo cały aktualny wynik.
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="ascii", newline="\n", dir=destination.parent,
            prefix=f".{destination.name}.", delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(contents)
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


class _Raster:
    def __init__(self) -> None:
        self.clear()

    def clear(self) -> None:
        self.pixels = bytearray(RASTER_SIZE * RASTER_SIZE)
        self.coverage = [[0] * GRID_SIZE for _ in range(GRID_SIZE)]

    def snapshot(self) -> Matrix:
        area = SAMPLES_PER_CELL ** 2
        return tuple(
            tuple((2 * MAX_VALUE * count + area) // (2 * area) for count in row)
            for row in self.coverage
        )

    def paint(
        self, start: tuple[float, float], end: tuple[float, float], radius: float,
    ) -> None:
        """Zamaluj odcinek z okrągłymi końcami. Jednostką jest próbka rastra."""
        x0, y0 = start
        x1, y1 = end
        dx, dy = x1 - x0, y1 - y0
        length_squared = dx * dx + dy * dy
        radius_squared = radius * radius
        x_min = max(0, math.floor(min(x0, x1) - radius))
        x_max = min(RASTER_SIZE, math.ceil(max(x0, x1) + radius))
        y_min = max(0, math.floor(min(y0, y1) - radius))
        y_max = min(RASTER_SIZE, math.ceil(max(y0, y1) + radius))

        for y in range(y_min, y_max):
            offset_y = y + 0.5 - y0
            row = self.coverage[y // SAMPLES_PER_CELL]
            for x in range(x_min, x_max):
                index = y * RASTER_SIZE + x
                if self.pixels[index]:
                    continue
                offset_x = x + 0.5 - x0
                position = 0.0
                if length_squared:
                    projection = (offset_x * dx + offset_y * dy) / length_squared
                    position = max(0.0, min(1.0, projection))
                distance_x = offset_x - dx * position
                distance_y = offset_y - dy * position
                if distance_x ** 2 + distance_y ** 2 <= radius_squared:
                    self.pixels[index] = 1
                    row[x // SAMPLES_PER_CELL] += 1


class DigitPad(ttk.Frame):
    """Widżet z siatką, podglądem wartości i opcjonalnym autozapisem."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        on_change: MatrixCallback | None = None,
        on_commit: MatrixCallback | None = None,
        autosave: str | os.PathLike[str] | None = None,
    ) -> None:
        super().__init__(master, padding=12)
        self._on_change = on_change
        self._on_commit = on_commit
        self._autosave = _output_path(autosave).resolve() if autosave is not None else None
        self._raster = _Raster()
        self._point: tuple[float, float] | None = None
        self._matrix = self._raster.snapshot()
        self._size = 320
        self._cell = self._size // GRID_SIZE
        self._brush = tk.DoubleVar(self, 1.0)
        self._status = tk.StringVar(self, "Rysuj lewym przyciskiem myszy.")
        self._build_interface()

    def _build_interface(self) -> None:
        self._heading_font = font.nametofont("TkHeadingFont", root=self).copy()
        self._heading_font.configure(weight="bold")
        ttk.Label(self, text="Rysunek", font=self._heading_font).grid(
            row=0, column=0, sticky="w",
        )
        ttk.Label(self, text="Macierz 8×8", font=self._heading_font).grid(
            row=0, column=1, sticky="w", padx=(16, 0),
        )
        canvas_options = dict(width=self._size, height=self._size, background="white",
                              highlightthickness=0, borderwidth=0)
        self._drawing = tk.Canvas(self, **canvas_options, cursor="crosshair")
        self._drawing.grid(row=1, column=0, pady=(6, 0))
        self._preview = tk.Canvas(self, **canvas_options)
        self._preview.grid(row=1, column=1, padx=(16, 0), pady=(6, 0))

        for index in range(GRID_SIZE + 1):
            position = min(self._size - 1, index * self._cell)
            self._drawing.create_line(position, 0, position, self._size,
                                      fill="#bac7c3", tags="grid")
            self._drawing.create_line(0, position, self._size, position,
                                      fill="#bac7c3", tags="grid")

        # Podgląd: 64 pola z wartością 0-15, odcień szarości jak pokrycie pola.
        self._preview_items = []
        for row in range(GRID_SIZE):
            for column in range(GRID_SIZE):
                x, y = column * self._cell, row * self._cell
                box = self._preview.create_rectangle(
                    x, y, min(x + self._cell, self._size - 1),
                    min(y + self._cell, self._size - 1),
                    fill="white", outline="#bac7c3",
                )
                number = self._preview.create_text(
                    x + self._cell / 2, y + self._cell / 2, text="0",
                )
                self._preview_items.append((box, number))

        controls = ttk.Frame(self)
        controls.grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Label(controls, text="Grubość").pack(side="left")
        ttk.Scale(controls, from_=0.25, to=2.0, variable=self._brush, length=112).pack(
            side="left", padx=8,
        )
        ttk.Button(controls, text="Wyczyść", command=self.clear).pack(side="left")
        ttk.Button(self, text="Zapisz CSV lub MEM…", command=self._choose_file).grid(
            row=2, column=1, sticky="w", padx=(16, 0), pady=(10, 0),
        )
        ttk.Label(self, textvariable=self._status, wraplength=self._size).grid(
            row=3, column=0, sticky="w", pady=(10, 0),
        )
        ttk.Label(self, text="0 – puste pole    15 – pełne pole").grid(
            row=3, column=1, sticky="w", padx=(16, 0), pady=(10, 0),
        )
        self._drawing.bind("<ButtonPress-1>", self._start)
        self._drawing.bind("<B1-Motion>", self._move)
        self._drawing.bind("<ButtonRelease-1>", self._finish)

    def get_matrix(self) -> Matrix:
        """Zwróć bieżący wynik jako niezmienną krotkę o kształcie 8×8."""
        return self._matrix

    def save(self, path: str | os.PathLike[str]) -> Path:
        """Zapisz aktualny wynik do wskazanego pliku."""
        return save_matrix(self._matrix, path)

    def clear(self) -> None:
        """Wyczyść rysunek. Zatwierdza macierz zer, także przy autozapisie."""
        self._point = None
        self._raster.clear()
        self._drawing.delete("ink")
        self._refresh()
        self._commit()

    def _start(self, event: tk.Event) -> None:
        self._point = None
        self._paint(event.x, event.y)

    def _move(self, event: tk.Event) -> None:
        if self._point is not None:
            self._paint(event.x, event.y)

    def _finish(self, event: tk.Event) -> None:
        if self._point is not None:
            self._paint(event.x, event.y)
            self._point = None
            self._commit()

    def _paint(self, x: float, y: float) -> None:
        end = (x, y)
        start = self._point if self._point is not None else end
        radius = self._brush.get() * self._cell / 2
        if start != end:
            self._drawing.create_line(*start, *end, width=2 * radius,
                                      capstyle="round", fill="black", tags="ink")
        elif self._point is None:
            self._drawing.create_oval(x - radius, y - radius, x + radius, y + radius,
                                      fill="black", outline="", tags="ink")

        scale = RASTER_SIZE / self._size
        self._raster.paint(
            (start[0] * scale, start[1] * scale), (x * scale, y * scale), radius * scale,
        )
        self._point = end
        self._drawing.tag_raise("grid")
        self._refresh()

    def _refresh(self) -> None:
        matrix = self._raster.snapshot()
        if matrix == self._matrix:
            return

        for index, (old_value, new_value) in enumerate(
            zip((value for row in self._matrix for value in row),
                (value for row in matrix for value in row)),
        ):
            if old_value == new_value:
                continue
            box, number = self._preview_items[index]
            shade = 255 - 17 * new_value
            self._preview.itemconfigure(box, fill=f"#{shade:02x}{shade:02x}{shade:02x}")
            self._preview.itemconfigure(number, text=str(new_value),
                                        fill="white" if shade < 128 else "black")
        self._matrix = matrix
        if self._on_change is not None:
            self._on_change(matrix)

    def _commit(self) -> None:
        if self._autosave is not None:
            self._save_to(self._autosave)
        if self._on_commit is not None:
            self._on_commit(self._matrix)

    def _save_to(self, path: Path) -> None:
        try:
            saved = self.save(path)
        except (OSError, ValueError) as error:
            self._status.set(f"Błąd zapisu. {error}")
        else:
            self._status.set(f"Zapisano {saved.name}")

    def _choose_file(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="Zapisz macierz 8×8",
            defaultextension=".csv", initialfile="cyfra_8x8",
            filetypes=[("Macierz CSV", "*.csv"), ("Pamięć FPGA", "*.mem")],
        )
        if path:
            self._save_to(Path(path))


def draw_digit(
    parent: tk.Misc | None = None,
    *,
    title: str = "Cyfra 8×8",
    autosave: str | os.PathLike[str] | None = None,
) -> Matrix | None:
    """Otwórz okno i zwróć macierz po zatwierdzeniu albo None po anulowaniu."""
    if autosave is not None:
        _output_path(autosave)

    owns_window = parent is None
    window = tk.Tk() if owns_window else tk.Toplevel(parent)
    try:
        window.title(title)
        window.resizable(False, False)
        result = None
        pad = DigitPad(window, autosave=autosave)
        pad.pack()

        def accept() -> None:
            nonlocal result
            result = pad.get_matrix()
            window.destroy()

        buttons = ttk.Frame(window, padding=(12, 0, 12, 12))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Anuluj", command=window.destroy).pack(side="right")
        ttk.Button(buttons, text="Zatwierdź cyfrę", command=accept).pack(side="right", padx=8)
        window.bind("<Escape>", lambda _event: window.destroy())
        if owns_window:
            window.mainloop()
        else:
            owner = parent.winfo_toplevel()
            if owner.winfo_viewable():
                window.transient(owner)
            if not window.winfo_viewable():
                window.wait_visibility()
            previous_grab = window.grab_current()
            window.grab_set()
            try:
                window.wait_window()
            finally:
                if previous_grab is not None and previous_grab.winfo_exists():
                    previous_grab.grab_set()
        return result
    finally:
        try:
            window.destroy()
        except tk.TclError:
            pass


def _matrix_text(matrix: Matrix) -> str:
    return "\n".join(" ".join(f"{value:2d}" for value in row) for row in matrix)


def _main() -> None:
    parser = argparse.ArgumentParser(
        prog="cyfra8x8", description="Narysuj cyfrę i odczytaj macierz 8×8.",
    )
    parser.add_argument("--output", help="Ścieżka autozapisu do pliku .csv lub .mem.")
    args = parser.parse_args()
    try:
        matrix = draw_digit(autosave=args.output)
    except (tk.TclError, ValueError) as error:
        parser.exit(1, f"Błąd: {error}\n")

    if matrix is not None:
        print(_matrix_text(matrix))
