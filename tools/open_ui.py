"""Open the UI and keep its local server alive; used by the Mac launcher."""

import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser


URL = "http://localhost:8978/"


def ready():
    try:
        with urlopen(URL + "api/ui/meta", timeout=1) as response:
            data = json.load(response)
            return response.status == 200 and data.get("law_count") == 1055 and "suites" in data
    except (URLError, OSError, ValueError):
        return False


def main():
    if ready():
        webbrowser.open(URL, new=2)
        print("Интерфейс уже работает:", URL)
        return
    root = Path(__file__).resolve().parents[1]
    server = subprocess.Popen([sys.executable, str(root / "main.py")], cwd=root)
    try:
        deadline = time.monotonic() + 30
        while not ready():
            if server.poll() is not None:
                raise SystemExit("Не удалось запустить сервис. Проверьте, свободен ли порт 8978.")
            if time.monotonic() > deadline:
                raise SystemExit("Сервис не ответил за 30 секунд. Посмотрите сообщение об ошибке выше.")
            time.sleep(0.1)
        webbrowser.open(URL, new=2)
        print("Интерфейс открыт:", URL)
        print("Оставьте это окно открытым. Для остановки сервиса нажмите Ctrl+C.")
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
