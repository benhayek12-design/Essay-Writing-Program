"""Optional games window, opened from the Windows header."""

import tkinter as tk
from tkinter import ttk


def open_menu(parent):
    window = tk.Toplevel(parent)
    window.title('Games')
    window.resizable(False, False)

    ttk.Label(window, text='No games installed.', padding=22).pack()
    return window
