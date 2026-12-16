from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

OLLAMA_URL = "http://127.0.0.1:11434"
MODEL_NAME = "qwen3:8b"
KEEP_ALIVE = "24h"


def log(message: str) -> None:
    print(message, flush=True)


def api_request(
    endpoint: str,
    payload: dict | None = None,
    timeout: int = 60,
) -> dict:
    url = f"{OLLAMA_URL}{endpoint}"

    data = None
    headers = {}

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )

    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def is_ollama_available() -> bool:
    try:
        api_request("/api/tags", timeout=3)
        return True
    except Exception:
        return False


def start_ollama() -> None:
    if is_ollama_available():
        log("[OK] Ollama API уже работает.")
        return

    ollama_path = shutil.which("ollama")

    if not ollama_path:
        raise RuntimeError(
            "Ollama не найден. Проверь установку Ollama "
            "и наличие команды ollama в PATH."
        )

    log("[INFO] Запускаю Ollama server...")

    log_file = open(
        LOG_DIR / "ollama.log",
        "a",
        encoding="utf-8",
    )

    subprocess.Popen(
        [ollama_path, "serve"],
        stdin=subprocess.DEVNULL,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        creationflags=(
            subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.DETACHED_PROCESS
        ),
        close_fds=True,
    )

    for _ in range(30):
        if is_ollama_available():
            log("[OK] Ollama server запущен.")
            return

        time.sleep(2)

    raise RuntimeError(
        "Не удалось запустить Ollama. "
        "Смотри logs/ollama.log."
    )


def get_available_models() -> set[str]:
    result = api_request("/api/tags")

    return {
        model["name"]
        for model in result.get("models", [])
    }


def pull_model() -> None:
    log(f"[INFO] Скачиваю модель {MODEL_NAME}...")

    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/pull",
        data=json.dumps({
            "model": MODEL_NAME,
            "stream": True,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=3600) as response:
        for line in response:
            if not line.strip():
                continue

            item = json.loads(line.decode("utf-8"))

            status = item.get("status", "")
            completed = item.get("completed")
            total = item.get("total")

            if completed is not None and total:
                percent = completed / total * 100
                log(f"{status}: {percent:.1f}%")
            elif status:
                log(status)

            if item.get("error"):
                raise RuntimeError(item["error"])

    log("[OK] Загрузка модели завершена.")


def load_model() -> None:
    log(f"[INFO] Загружаю {MODEL_NAME} в память...")

    api_request(
        "/api/generate",
        {
            "model": MODEL_NAME,
            "prompt": "",
            "stream": False,
            "keep_alive": KEEP_ALIVE,
            "options": {
                "num_predict": 0,
            },
        },
        timeout=900,
    )

    log("[OK] Запрос на загрузку модели выполнен.")


def verify_model_loaded() -> None:
    result = api_request("/api/ps")

    loaded_models = result.get("models", [])

    for model in loaded_models:
        if model.get("name", "").startswith(MODEL_NAME):
            size = model.get("size", 0) / (1024 ** 3)
            size_vram = model.get("size_vram", 0) / (1024 ** 3)

            log(f"[OK] Модель загружена: {model['name']}")
            log(f"[INFO] Размер модели: {size:.2f} GB")
            log(f"[INFO] Используется VRAM: {size_vram:.2f} GB")
            return

    raise RuntimeError(
        "Модель не обнаружена в списке загруженных моделей."
    )


def unload_model() -> None:
    if not is_ollama_available():
        log("[INFO] Ollama не запущен. Выгружать нечего.")
        return

    log(f"[INFO] Выгружаю {MODEL_NAME}...")

    api_request(
        "/api/generate",
        {
            "model": MODEL_NAME,
            "prompt": "",
            "keep_alive": 0,
        },
        timeout=120,
    )

    log("[OK] Модель выгружена из памяти.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--stop",
        action="store_true",
        help="Выгрузить модель из памяти.",
    )
    args = parser.parse_args()

    try:
        if args.stop:
            unload_model()
            return 0

        start_ollama()

        available_models = get_available_models()

        if not any(
            name == MODEL_NAME
            or name.startswith(MODEL_NAME + ":")
            for name in available_models
        ):
            pull_model()

        load_model()
        verify_model_loaded()

        log("[SUCCESS] LLM готова к работе.")
        return 0

    except Exception as error:
        log(f"[ERROR] {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())