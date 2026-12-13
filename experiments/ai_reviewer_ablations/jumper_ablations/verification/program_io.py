"""Running a stdin/stdout program in-process, once per input.

ECCO's programs are competitive-programming submissions. They read standard
input and print to standard output in every way Python allows - ``input()``,
``sys.stdin.readline``, ``sys.stdin.buffer``, ``open(0)``,
``os.read(0, os.fstat(0).st_size)`` - and stop with ``exit()`` wherever they
like. A usecase runs one inside a notebook cell, once per scaled input, so
every one of those has to read that input and everything printed has to be
collected rather than shown.

Standalone and stdlib-only on purpose: the ECCO usecase builder pastes this
file into each notebook, so that the notebook runs by hand, and cli.verify's
child loads it from beside itself, so that a measurement never imports the
harness. Both run the same code.

No ``from __future__`` import, unlike the rest of the package: pasted into a
notebook cell after other code, it would be a SyntaxError.
"""

import builtins
import io
import os
import sys
import tempfile
import threading


def _read_line(prompt: object = "") -> str:
    """``input()`` against whatever ``sys.stdin`` is now.

    A Jupyter kernel replaces the builtin with a request to the frontend,
    which the harness's client refuses, so the interpreter's own behaviour is
    restored here for the length of one run.
    """
    if prompt:
        sys.stdout.write(str(prompt))
    line = sys.stdin.readline()
    if not line:
        raise EOFError("EOF when reading a line")
    return line[:-1] if line.endswith("\n") else line


class _KeptBytes(io.BytesIO):
    """A buffer that outlives ``sys.stdout.close()`` in the program."""

    def close(self) -> None:
        pass


class ProgramIO:
    """Feed *text* to a program on standard input and collect what it prints.

        with ProgramIO(text) as program_io:
            ...  # the program, verbatim
        program_io.output

    File descriptor 0 is redirected as well as ``sys.stdin``, to a real file
    rather than a pipe, so ``open(0)`` and ``os.fstat(0).st_size`` see the
    input too. ``SystemExit`` ends the run rather than the process, and a
    thread the program started and did not join is joined before the output
    is read, as the interpreter would at exit.
    """

    def __init__(self, text: str):
        self.text = text
        self.output = ""

    def __enter__(self) -> "ProgramIO":
        self._threads = set(threading.enumerate())
        self._input_file = tempfile.TemporaryFile()
        self._input_file.write(self.text.encode("utf-8"))
        self._input_file.flush()
        self._input_file.seek(0)
        self._saved_descriptor = os.dup(0)
        os.dup2(self._input_file.fileno(), 0)

        self._saved_streams = (sys.stdin, sys.stdout)
        self._saved_input = builtins.input
        self._output_buffer = _KeptBytes()
        descriptor_zero = io.FileIO(
            0,
            "r",
            closefd=False,
        )
        sys.stdin = io.TextIOWrapper(
            io.BufferedReader(descriptor_zero),
            encoding="utf-8",
        )
        sys.stdout = io.TextIOWrapper(
            self._output_buffer,
            encoding="utf-8",
            write_through=True,
        )
        builtins.input = _read_line
        return self

    def __exit__(self, exception_type, exception, traceback) -> bool:
        current = threading.current_thread()
        for thread in threading.enumerate():
            if thread in self._threads or thread is current or thread.daemon:
                continue
            thread.join()
        try:
            sys.stdout.flush()
        except ValueError:
            # The program closed its standard output; what it wrote is in
            # the buffer all the same.
            pass
        self.output = self._output_buffer.getvalue().decode(
            "utf-8",
            errors="replace",
        )

        builtins.input = self._saved_input
        sys.stdin, sys.stdout = self._saved_streams
        os.dup2(self._saved_descriptor, 0)
        os.close(self._saved_descriptor)
        self._input_file.close()
        return exception_type is not None and issubclass(exception_type, SystemExit)
