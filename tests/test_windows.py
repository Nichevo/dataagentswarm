"""What happens on a real Windows PC while files are open in another program? On other computers there is nothing to try.

    python tests/test_windows.py

A program such as Excel keeps others from writing in a file, and some keep them from reading it too. tests/test_open_files.py plays that. Here it is Windows itself that says no.
"""
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from made_up import as_known, business, put

from swarm import runner

READ, WRITE, NOBODY, ONLY_READING, THERE = 0x80000000, 0x40000000, 0, 1, 3


@contextmanager
def held(file, others):
    """The file is open, and `others` says what other programs may do with it."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW(str(file), READ | WRITE, others, None, THERE, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel.CloseHandle(handle)


def main():
    if sys.platform != "win32":
        print("This is not Windows, so there is nothing to try")
        return True
    results = []

    def check(what, fine):
        results.append(bool(fine))
        print(f"{'fine' if fine else 'BAD '} {what}", flush=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        files, keep = put(as_known(business("clinic", 1)[0]), Path(folder) / "files"), Path(folder) / "keep"
        first = runner.run(files, keep, tell=lambda _: None)
        check("a run", (first / "page.html").exists() and (keep / "page.html").exists())
        with held(keep / "memory.csv", ONLY_READING), held(keep / "questions.csv", ONLY_READING), held(keep / "page.html", ONLY_READING):
            second = runner.run(files, keep, tell=lambda _: None)
        check("a run while the memory, the questions and the page are open", (second / "page.html").exists() and (keep / "memory-new.csv").exists() and (keep / "page-new.html").exists())
        third = runner.run(files, keep, tell=lambda _: None)
        check("the next run puts them together", (third / "page.html").exists() and not (keep / "memory-new.csv").exists())
        name = max(files.glob("*.csv"), key=lambda f: f.stat().st_size)
        with held(name, ONLY_READING):
            fourth = runner.run(files, keep, tell=lambda _: None)
        check("a file of yours is open, but may be read", len((fourth / "chosen").exists() and list((fourth / "chosen").glob("*.csv"))) == len(list((first / "chosen").glob("*.csv"))))
        with held(name, NOBODY):
            fifth = runner.run(files, keep, tell=lambda _: None)
        asked = "".join(f.read_text(encoding="utf-8") for f in (fifth / "questions").glob("*.csv"))
        check("a file of yours is open, and nobody may read it", (fifth / "page.html").exists() and "was open in another program" in asked)
    return all(results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
