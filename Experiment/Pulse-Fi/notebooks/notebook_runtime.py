"""Create nbformat-4 notebooks and execute Python cells with local display hooks.

This small first-party runner needs only the plotting environment. Saved sources
retain normal IPython display imports and can be rerun in Jupyter unchanged.
"""
import base64
import contextlib
import io
import json
import os
import sys
import textwrap
import uuid
from pathlib import Path


class NotebookBuilder:
    def __init__(self):
        self.cells = []

    def markdown(self, source):
        self.cells.append({"cell_type": "markdown", "id": uuid.uuid4().hex[:12],
                           "metadata": {}, "source": textwrap.dedent(source).strip()})

    def code(self, source):
        self.cells.append({"cell_type": "code", "id": uuid.uuid4().hex[:12],
                           "metadata": {}, "source": textwrap.dedent(source).strip(),
                           "execution_count": None, "outputs": []})

    def execute_and_save(self, path, project_root, metadata=None):
        path, project_root = Path(path), Path(project_root)
        config = project_root/"artifacts/reports/.matplotlib"
        config.mkdir(parents=True, exist_ok=True)
        os.environ["MPLCONFIGDIR"] = str(config)
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        class RichText:
            def __init__(self, value, mime): self.value, self.mime = value, mime

        outputs = []

        def display(value):
            data = {value.mime: value.value} if isinstance(value, RichText) else {"text/plain": repr(value)}
            outputs.append({"output_type": "display_data", "metadata": {}, "data": data})

        def show(*args, **kwargs):
            for number in plt.get_fignums():
                figure = plt.figure(number)
                buffer = io.BytesIO()
                figure.savefig(buffer, format="png", dpi=110, bbox_inches="tight")
                outputs.append({"output_type": "display_data", "metadata": {},
                                "data": {"image/png": base64.b64encode(buffer.getvalue()).decode("ascii")}})

        class Stream(io.TextIOBase):
            def __init__(self, name): self.name = name

            def write(self, value):
                if value:
                    if outputs and outputs[-1].get("output_type") == "stream" and outputs[-1]["name"] == self.name:
                        outputs[-1]["text"] += value
                    else:
                        outputs.append({"output_type": "stream", "name": self.name, "text": value})
                return len(value)

            def flush(self): pass

        previous_show = plt.show
        plt.show = show
        namespace = {"__name__": "__main__", "display": display,
                     "HTML": lambda value: RichText(value, "text/html"),
                     "Markdown": lambda value: RichText(value, "text/markdown")}
        execution_count = 0
        try:
            for cell in self.cells:
                if cell["cell_type"] != "code": continue
                execution_count += 1
                outputs = cell["outputs"]
                source = "\n".join(line for line in cell["source"].splitlines()
                    if line.strip() not in {"%matplotlib inline", "from IPython.display import HTML, Markdown, display"})
                with contextlib.redirect_stdout(Stream("stdout")), contextlib.redirect_stderr(Stream("stderr")):
                    exec(compile(source, f"{path.name}:cell-{execution_count}", "exec"), namespace)
                cell["execution_count"] = execution_count
        finally:
            plt.show = previous_show
            plt.close("all")
        notebook = {"nbformat": 4, "nbformat_minor": 5, "cells": self.cells,
                    "metadata": {
                        "kernelspec": {"display_name": "Python 3 (Pulse-Fi .venv)", "language": "python", "name": "python3"},
                        "language_info": {"name": "python", "version": sys.version.split()[0]},
                        "pulsefi": {**(metadata or {}), "execution_method": "Local Python cell execution with HTML/Markdown/Matplotlib display adapters"},
                    }}
        # Use the official schema validator when available, without requiring a
        # download to calculate or view this notebook's saved outputs.
        try:
            import nbformat
        except ImportError:
            pass
        else:
            nbformat.validate(nbformat.from_dict(notebook))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
        figures = sum("image/png" in output.get("data", {}) for cell in self.cells
                      for output in cell.get("outputs", []))
        print(json.dumps({"notebook": str(path), "executed_code_cells": execution_count,
                          "embedded_figures": figures}, indent=2))
        return notebook
