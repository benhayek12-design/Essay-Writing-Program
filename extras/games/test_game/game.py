"""An empty play area for checking the lifecycle without an active timer."""
from tkinter import ttk

from ..base_game import BaseGame


class Game(BaseGame):
    instructions = 'Start a session, switch to another window, then click Resume to return.'

    def build(self, parent):
        ttk.Label(parent, text='Test play area', anchor='center').pack(fill='both', expand=True)
