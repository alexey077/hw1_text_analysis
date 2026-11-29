#!/bin/bash
set -e
cd -- "$(dirname "$0")"

ui_python=""
for ui_candidate in .venv/bin/python python3.12 python3; do
  if command -v "$ui_candidate" >/dev/null 2>&1; then
    if "$ui_candidate" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'; then
      ui_python="$ui_candidate"
      break
    fi
  fi
done

if [ -z "$ui_python" ]; then
  printf 'Для запуска нужен Python 3.12. Установите его и откройте этот файл повторно.\n'
  read -r -p 'Нажмите Enter, чтобы закрыть окно. ' ui_answer
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  "$ui_python" -m venv .venv
fi
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.lock
exec .venv/bin/python tools/open_ui.py
