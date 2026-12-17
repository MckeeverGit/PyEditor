#!/usr/bin/env python3
"""{{title}}

A desktop window app using tkinter (built into Python).

Author:  {{author}}
Created: {{date}}
"""

import tkinter as tk
from tkinter import ttk


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("{{title}}")
        self.geometry("480x320")

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)

        self.label = ttk.Label(frame, text="Hello!", font=("", 16))
        self.label.pack(pady=12)

        ttk.Button(frame, text="Click me", command=self.on_click).pack()

    def on_click(self):
        {{cursor}}self.label.config(text="Button clicked")


if __name__ == "__main__":
    App().mainloop()
