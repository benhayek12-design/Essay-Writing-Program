#!/bin/bash
set -euo pipefail

pause_on_error() {
    if [[ -t 0 ]]; then read -r -p 'Press Return to close. ' || true; fi
}
trap pause_on_error ERR

if [[ "$(uname -s)" != Darwin ]]; then
    echo 'This launcher is for macOS.'
    exit 1
fi

project_dir="$(cd "$(dirname "$0")" && pwd)"
app_data="$HOME/Library/Application Support/Essay Writer V19"
venv="$app_data/python"
requirements="$project_dir/requirements.txt"
stamp="$venv/.installed-requirements"
python_bin="${ESSAY_WRITER_PYTHON:-python3}"

if [[ ! -x "$venv/bin/python" ]] || ! "$venv/bin/python" -c 'import tkinter' >/dev/null 2>&1; then
    if ! "$python_bin" -c 'import sys, _tkinter; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        echo 'Install Python 3.10 or later with Tkinter from https://www.python.org/downloads/macos/.'
        echo 'Then run this launcher again.'
        pause_on_error
        exit 1
    fi
    "$python_bin" -m venv "$venv"
fi

if [[ ! -f "$stamp" ]] || ! cmp -s "$requirements" "$stamp" ||
   ! "$venv/bin/python" -c 'import docx, lxml.etree' >/dev/null 2>&1; then
    "$venv/bin/python" -m pip --disable-pip-version-check install -r "$requirements"
    cp "$requirements" "$stamp"
fi

"$venv/bin/python" "$project_dir/Essay_Writer_V19_Mac.py"
