import gc
import tkinter as tk

import pytest


@pytest.fixture(scope="module")
def tk_app():
    # Tk expects one interpreter on the UI thread. Give each test its own window.
    app = tk.Tk()
    app.withdraw()
    yield app
    app.destroy()
    del app
    gc.collect()
