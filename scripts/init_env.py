"""Создать локальный .env с правами 0600. Не менять существующие настройки."""

import os
import secrets
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".env.example").read_text(encoding="utf-8")
    for key in ("JWT_SECRET", "MEDBOT_PASSWORD", "POSTGRES_PASSWORD"):
        text = text.replace(f"{key}=\n", f"{key}={secrets.token_hex(32)}\n")
    try:
        fd = os.open(root / ".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print(".env уже существует, настройки сохранены.")
        return
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(text)
    print("Создан локальный .env")


if __name__ == "__main__":
    main()
