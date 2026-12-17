#!/usr/bin/env sh
# Launcher for NachaLibre on Linux and macOS.
# Checks for Python 3.10+, offers to open python.org if missing/outdated,
# and otherwise runs `python -m nachalibre` with all passed arguments.

# Treat unset variables as errors while allowing normal empty values.
set -u

# Minimum interpreter version and the official page shown if it is unavailable.
PYTHON_DOWNLOAD_URL="https://www.python.org/downloads/"
MIN_MAJOR=3
MIN_MINOR=10

# Resolve directory containing this launcher and the project root (one level up).
# Follow symlinks so a copied link still points back to the real project directory.
SCRIPT_PATH=$0
if command -v readlink >/dev/null 2>&1; then
    while [ -L "$SCRIPT_PATH" ]; do
        LINK_TARGET=$(readlink "$SCRIPT_PATH")
        case "$LINK_TARGET" in
            /*) SCRIPT_PATH=$LINK_TARGET ;;
            *) SCRIPT_PATH="$(dirname "$SCRIPT_PATH")/$LINK_TARGET" ;;
        esac
    done
fi
LAUNCHER_DIR=$(CDPATH= cd -- "$(dirname -- "$SCRIPT_PATH")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -- "$LAUNCHER_DIR/.." && pwd)

# Return success only when the candidate meets the minimum Python version.
is_valid_python() {
    candidate=$1
    # macOS's system Python may trigger an Xcode tools install prompt if tools are absent.
    if [ "$(uname -s 2>/dev/null || echo '')" = "Darwin" ] && [ "$candidate" = "/usr/bin/python3" ]; then
        if ! xcode-select -p >/dev/null 2>&1; then
            return 1
        fi
    fi
    "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info >= ($MIN_MAJOR, $MIN_MINOR) else 1)" >/dev/null 2>&1
}

# The GUI needs tkinter; a valid interpreter without it can still run CLI mode.
has_tkinter() {
    candidate=$1
    "$candidate" -c "import tkinter" >/dev/null 2>&1
}

# Capture an older candidate's version for a clear error message if no usable Python exists.
get_python_version() {
    candidate=$1
    if [ "$(uname -s 2>/dev/null || echo '')" = "Darwin" ] && [ "$candidate" = "/usr/bin/python3" ]; then
        if ! xcode-select -p >/dev/null 2>&1; then
            return 1
        fi
    fi
    "$candidate" -c "import sys; print('%s.%s' % sys.version_info[:2])" 2>/dev/null
}

# Start a browser using the standard opener available on this operating system.
open_download_page() {
    url=$1
    case "$(uname -s 2>/dev/null || echo '')" in
        Darwin)
            if command -v open >/dev/null 2>&1; then
                open "$url" >/dev/null 2>&1 &
                return 0
            fi
            ;;
        *)
            for opener in xdg-open gio sensible-browser; do
                if command -v "$opener" >/dev/null 2>&1; then
                    if [ "$opener" = "gio" ]; then
                        gio open "$url" >/dev/null 2>&1 &
                    else
                        "$opener" "$url" >/dev/null 2>&1 &
                    fi
                    return 0
                fi
            done
            ;;
    esac
    return 1
}

prompt_for_download() {
    # Send the reason and download address to stderr so stdout remains usable for CLI output.
    reason=$1
    printf '%s\n' "$reason" >&2
    printf 'Download Python %s.%s or newer from: %s\n' "$MIN_MAJOR" "$MIN_MINOR" "$PYTHON_DOWNLOAD_URL" >&2

    if [ ! -t 0 ]; then
        # A non-interactive launch cannot answer a prompt, so only print the download details.
        return 0
    fi

    printf 'Open the Python download page in your browser now? [y/N]: ' >&2
    IFS= read -r answer || answer=""
    case "$answer" in
        [Yy]|[Yy][Ee][Ss])
            if open_download_page "$PYTHON_DOWNLOAD_URL"; then
                printf 'Opened %s\n' "$PYTHON_DOWNLOAD_URL" >&2
            else
                printf 'Could not launch a browser automatically. Please visit: %s\n' "$PYTHON_DOWNLOAD_URL" >&2
            fi
            ;;
    esac
}

# The first Tk-enabled interpreter is preferred; these hold the CLI-only fallback and error detail.
PYTHON_BIN=""
FALLBACK_PYTHON_BIN=""
FOUND_OLD_VERSION=""

# Test a candidate and update the shared selections when it is usable.
consider_python() {
    candidate=$1
    [ -x "$candidate" ] || return 1
    if is_valid_python "$candidate"; then
        if has_tkinter "$candidate"; then
            PYTHON_BIN=$candidate
            return 0
        fi
        if [ -z "$FALLBACK_PYTHON_BIN" ]; then
            FALLBACK_PYTHON_BIN=$candidate
        fi
        return 1
    fi
    if [ -z "$FOUND_OLD_VERSION" ]; then
        ver=$(get_python_version "$candidate" || true)
        if [ -n "$ver" ]; then
            FOUND_OLD_VERSION=$ver
        fi
    fi
    return 1
}

# Search all PATH entries (so a shim without tkinter does not hide system python3),
# then common system locations, preferring a Python 3.10+ build with tkinter.
# Temporarily split on colons so every PATH directory can be tested independently.
OLD_IFS=$IFS
IFS=:
for dir in ${PATH:-} /usr/bin /usr/local/bin /opt/homebrew/bin; do
    [ -n "$dir" ] || continue
    for name in python3 python; do
        if consider_python "$dir/$name"; then
            break 2
        fi
    done
done
IFS=$OLD_IFS

# Use the CLI-only option if all valid interpreters lack tkinter.
if [ -z "$PYTHON_BIN" ] && [ -n "$FALLBACK_PYTHON_BIN" ]; then
    PYTHON_BIN=$FALLBACK_PYTHON_BIN
fi

# Stop before launch when Python is missing or too old, and offer the download page.
if [ -z "$PYTHON_BIN" ]; then
    if [ -n "$FOUND_OLD_VERSION" ]; then
        prompt_for_download "NachaLibre requires Python $MIN_MAJOR.$MIN_MINOR or newer (found Python $FOUND_OLD_VERSION)."
    else
        prompt_for_download "Python $MIN_MAJOR.$MIN_MINOR or newer is required to run NachaLibre, but Python was not found."
    fi
    exit 1
fi

# Add the project root so Python can import NachaLibre even when it is not installed.
if [ -n "${PYTHONPATH:-}" ]; then
    export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"
else
    export PYTHONPATH="$PROJECT_ROOT"
fi

# When launched from inside Launchers/ (or with no arguments outside a workspace),
# switch to the project root so ScriptFiles/, SourceCSVs/, and NachaOutput/ resolve.
# Keep the caller's current directory when it appears to be an intentional workspace.
CURRENT_DIR=$(pwd)
if [ "$CURRENT_DIR" = "$LAUNCHER_DIR" ] || { [ "$#" -eq 0 ] && [ ! -d "ScriptFiles" ]; }; then
    cd "$PROJECT_ROOT" || exit 1
fi

# Replace the shell process with NachaLibre and forward every original command-line argument.
exec "$PYTHON_BIN" -m nachalibre "$@"
