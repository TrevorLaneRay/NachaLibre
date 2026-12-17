# Module runner for ``python -m nachalibre``.

import sys
import webbrowser

PYTHON_DOWNLOAD_URL = "https://www.python.org/downloads/"
MIN_PYTHON = (3, 10)


def _check_python_version():
    # Stop older Python runtimes before NachaLibre imports features they lack.
    if sys.version_info >= MIN_PYTHON:
        return True

    found = "%s.%s" % sys.version_info[:2]
    required = "%s.%s" % MIN_PYTHON
    sys.stderr.write(
        "NachaLibre requires Python %s or newer (found Python %s).\n"
        "Download Python from: %s\n"
        % (required, found, PYTHON_DOWNLOAD_URL)
    )
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            sys.stderr.write("Open the Python download page in your browser now? [y/N]: ")
            sys.stderr.flush()
            answer = sys.stdin.readline().strip().lower()
        except OSError:
            answer = ""
        if answer in ("y", "yes"):
            webbrowser.open(PYTHON_DOWNLOAD_URL)
    return False


if __name__ == "__main__":
    if not _check_python_version():
        sys.exit(1)
    from .cli import main

    sys.exit(main())
