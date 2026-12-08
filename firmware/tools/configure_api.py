#!/usr/bin/env python3

import json
import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

KEY_FILE = Path.home() / ".wildlife_api_key"

HEADER_FILE = PROJECT_ROOT / "main" / "api_secrets.h"


def main():

    if not KEY_FILE.is_file():

        raise SystemExit(
            "ERROR: API-key file not found."
        )

    api_key = KEY_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if not api_key:

        raise SystemExit(
            "ERROR: API-key file is empty."
        )

    if any(
        ord(char) < 33 or ord(char) > 126
        for char in api_key
    ):

        raise SystemExit(
            "ERROR: API key contains unsupported characters."
        )

    key_literal = json.dumps(api_key)

    content = (
        "#ifndef API_SECRETS_H\n"
        "#define API_SECRETS_H\n\n"
        f"#define SERVER_API_KEY {key_literal}\n\n"
        "#endif\n"
    )

    temporary_file = HEADER_FILE.with_suffix(".tmp")

    os.umask(0o077)

    temporary_file.write_text(
        content,
        encoding="utf-8"
    )

    temporary_file.chmod(0o600)

    temporary_file.replace(HEADER_FILE)

    print("API configuration generated successfully.")
    print(f"Header: {HEADER_FILE}")
    print(f"API key length: {len(api_key)} characters")
    print("API key value: [REDACTED]")


if __name__ == "__main__":

    main()
