#!/usr/bin/env sh
# Launcher for NachaLibre on Linux and macOS.
# Checks for Python 3.10+, offers to open python.org if missing/outdated,
# and otherwise runs `python -m nachalibre` with all passed arguments.

set -u

PYTHON_DOWNLOAD_URL="https://www.python.org/downloads/"
MIN_MAJOR=3
MIN_MINOR=10

# Resolve directory containing this launcher and the project root (one level up).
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

is_valid_python() {
    candidate=$1
    if [ "$(uname -s 2>/dev/null || echo '')" = "Darwin" ] && [ "$candidate" = "/usr/bin/python3" ]; then
        if ! xcode-select -p >/dev/null 2>&1; then
            return 1
        fi
    fi
    "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info >= ($MIN_MAJOR, $MIN_MINOR) else 1)" >/dev/null 2>&1
}

has_tkinter() {
    candidate=$1
    "$candidate" -c "import tkinter" >/dev/null 2>&1
}

get_python_version() {
    candidate=$1
    if [ "$(uname -s 2>/dev/null || echo '')" = "Darwin" ] && [ "$candidate" = "/usr/bin/python3" ]; then
        if ! xcode-select -p >/dev/null 2>&1; then
            return 1
        fi
    fi
    "$candidate" -c "import sys; print('%s.%s' % sys.version_info[:2])" 2>/dev/null
}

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
    reason=$1
    printf '%s\n' "$reason" >&2
    printf 'Download Python %s.%s or newer from: %s\n' "$MIN_MAJOR" "$MIN_MINOR" "$PYTHON_DOWNLOAD_URL" >&2

    if [ ! -t 0 ]; then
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

PYTHON_BIN=""
FALLBACK_PYTHON_BIN=""
FOUND_OLD_VERSION=""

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

if [ -z "$PYTHON_BIN" ] && [ -n "$FALLBACK_PYTHON_BIN" ]; then
    PYTHON_BIN=$FALLBACK_PYTHON_BIN
fi

if [ -z "$PYTHON_BIN" ]; then
    if [ -n "$FOUND_OLD_VERSION" ]; then
        prompt_for_download "NachaLibre requires Python $MIN_MAJOR.$MIN_MINOR or newer (found Python $FOUND_OLD_VERSION)."
    else
        prompt_for_download "Python $MIN_MAJOR.$MIN_MINOR or newer is required to run NachaLibre, but Python was not found."
    fi
    exit 1
fi

if [ -n "${PYTHONPATH:-}" ]; then
    export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"
else
    export PYTHONPATH="$PROJECT_ROOT"
fi

# When launched from inside Launchers/ (or with no arguments outside a workspace),
# switch to the project root so ScriptFiles/, SourceCSVs/, and NachaOutput/ resolve.
CURRENT_DIR=$(pwd)
if [ "$CURRENT_DIR" = "$LAUNCHER_DIR" ] || { [ "$#" -eq 0 ] && [ ! -d "ScriptFiles" ]; }; then
    cd "$PROJECT_ROOT" || exit 1
fi

exec "$PYTHON_BIN" -m nachalibre "$@"
