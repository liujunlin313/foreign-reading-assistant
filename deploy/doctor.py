"""Check the two URLs on the advertised wireless interface using standard Python."""
import json
from pathlib import Path
import ssl
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".reader-local"


def main():
    network = dict(line.partition("=")[::2] for line in (STATE / "network.env").read_text().splitlines())
    ip = network["LAN_IP"]
    client = build_opener(ProxyHandler({}), HTTPSHandler(
        context=ssl.create_default_context(cafile=str(STATE / "reader-ca.crt"))))
    http = f"http://{ip}:{network['HTTP_PORT']}"
    https = f"https://{ip}:{network['HTTPS_PORT']}"
    success = True
    for label, url in [("HTTP", http + "/api/v1/system/health"),
                       ("Trusted HTTPS", https + "/api/v1/system/health"),
                       ("Public shelf", https + "/api/v1/catalog?limit=1"),
                       ("Versioned book shelf", https + "/api/v1/library/books?limit=1")]:
        try:
            with client.open(url, timeout=12) as response:
                body = json.load(response)
            detail = ""
            if label == "Public shelf":
                detail = f" / {body['total']} publications / {len(body['languages'])} languages"
            print(f"OK {label}{detail}")
        except (OSError, HTTPError, URLError, ValueError, KeyError) as err:
            print(f"FAIL {label}: {err}")
            success = False
    if not success:
        print("Check Docker Desktop, the active Wi-Fi address and the local CA. "
              "If other devices alone fail, check the host firewall and hotspot client isolation.")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
