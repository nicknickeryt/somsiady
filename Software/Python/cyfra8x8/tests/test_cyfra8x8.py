import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk

from cyfra8x8 import DigitPad, _Raster, draw_digit, save_matrix


class MatrixTests(unittest.TestCase):
    def test_quantization_and_overlapping_strokes(self):
        raster = _Raster()
        upper = ((-40, 8), (95, 8), 8)
        raster.paint(*upper)
        partial = raster.snapshot()
        self.assertEqual(partial[0][:2], (8, 8))
        self.assertEqual(partial[1], (0,) * 8)

        raster.paint(*upper)
        self.assertEqual(raster.snapshot(), partial)
        raster.paint((-40, 24), (95, 24), 8)
        self.assertEqual(raster.snapshot()[0][:2], (15, 15))

        raster.clear()
        self.assertEqual(raster.snapshot(), ((0,) * 8,) * 8)

    def test_csv_and_mem_keep_row_major_order(self):
        matrix = tuple(
            tuple((2 * row + column) % 16 for column in range(8))
            for row in range(8)
        )
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            csv_path = save_matrix(matrix, directory / "próba macierzy.csv")
            mem_path = save_matrix(matrix, directory / "próba macierzy.mem")

            rows = csv_path.read_text().splitlines()
            numbers = tuple(tuple(map(int, row.split(","))) for row in rows)
            self.assertEqual(numbers, matrix)
            words = mem_path.read_text().splitlines()
            self.assertEqual(words, [f"{value:X}" for row in matrix for value in row])

            save_matrix(((0,) * 8,) * 8, csv_path)
            self.assertEqual(csv_path.read_bytes(), b"0,0,0,0,0,0,0,0\n" * 8)
            self.assertEqual(len(list(directory.iterdir())), 2)

    def test_rejects_wrong_shape_range_and_suffix(self):
        zeros = ((0,) * 8,) * 8
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cases = [
                (zeros[:7], "invalid.csv"),
                (((16,) * 8,) * 8, "invalid.mem"),
                (zeros, "invalid.txt"),
            ]
            for matrix, name in cases:
                with self.subTest(name=name, matrix=matrix):
                    path = root / name
                    with self.assertRaises(ValueError):
                        save_matrix(matrix, path)
                    self.assertFalse(path.exists())


@unittest.skipUnless(os.environ.get("CYFRA8X8_TEST_GUI") == "1", "wymaga sesji graficznej")
class TkTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)

    def test_drawing_updates_preview_and_autosaves_after_release(self):
        changed = []
        committed = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "digit.csv"
            pad = DigitPad(self.root, on_change=changed.append,
                           on_commit=committed.append, autosave=path)
            pad.pack()
            self.root.update()
            drawing = pad._drawing

            drawing.event_generate("<ButtonPress-1>", x=20, y=20)
            drawing.event_generate("<Motion>", x=105, y=20, state=0x0100)
            self.root.update()
            self.assertEqual(pad.get_matrix()[0][1], 15)
            self.assertEqual(pad._preview.itemcget(pad._preview_items[1][1], "text"), "15")
            self.assertEqual(changed[-1], pad.get_matrix())
            self.assertFalse(path.exists())

            drawing.event_generate("<ButtonRelease-1>", x=105, y=20)
            self.root.update()
            self.assertEqual(committed, [pad.get_matrix()])
            self.assertTrue(path.is_file())
            pad.clear()
            self.assertEqual(committed[-1], ((0,) * 8,) * 8)
            self.assertEqual(path.read_bytes(), b"0,0,0,0,0,0,0,0\n" * 8)

    def test_dialog_returns_matrix_to_parent(self):
        self.root.update()

        def approve():
            dialog = next(widget for widget in self.root.winfo_children()
                          if isinstance(widget, tk.Toplevel))
            for container in dialog.winfo_children():
                for button in container.winfo_children():
                    if isinstance(button, ttk.Button) and button.cget("text") == "Zatwierdź cyfrę":
                        button.invoke()
                        return
            dialog.destroy()

        self.root.after(100, approve)

        def close_dialog():
            for child in self.root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    child.destroy()

        timeout = self.root.after(2000, close_dialog)
        self.addCleanup(self.root.after_cancel, timeout)
        self.assertEqual(draw_digit(self.root), ((0,) * 8,) * 8)


if __name__ == "__main__":
    unittest.main()
