import json
import os
from pathlib import Path
from getpass import getpass

ssid = input("Wi-Fi SSID: ")
password = getpass("Wi-Fi password: ")

if not 1 <= len(ssid.encode()) <= 32:
    raise SystemExit("Invalid SSID length")

if not 8 <= len(password.encode()) <= 63:
    raise SystemExit("Invalid Wi-Fi password length")

path = Path("main/network_secrets.h")

os.umask(0o077)

path.write_text(
    "#ifndef NETWORK_SECRETS_H\n"
    "#define NETWORK_SECRETS_H\n\n"
    f"#define WIFI_SSID {json.dumps(ssid, ensure_ascii=False)}\n"
    f"#define WIFI_PASSWORD {json.dumps(password, ensure_ascii=False)}\n\n"
    "#endif\n"
)

os.chmod(path, 0o600)

print("Network configuration created successfully.")
