import json
import sys
import time
import urllib.error
import urllib.request

BASE_URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8080"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(method: str, path: str, body: dict | None = None) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")


def main() -> None:
    targets = ["https://example.com/esof401", "https://docs.python.org/3/", "https://fastapi.tiangolo.com/", "https://prometheus.io/", "https://grafana.com/"]
    print(f"Generating traffic against {BASE_URL} ...")
    print("GET /health ->", *request("GET", "/health"))
    codes = [json.loads(body)["code"] for url in targets for status, body in [request("POST", "/shorten", {"url": url})] if status == 201]
    for _ in range(5):
        for code in codes:
            request("GET", f"/r/{code}")
            request("GET", f"/stats/{code}")
            time.sleep(0.05)
    for bad in ["javascript:alert(1)", "ftp://example.com/file", "", "invalid-url"]:
        print(f"POST /shorten ({bad!r}) ->", request("POST", "/shorten", {"url": bad})[0])
    for missing in ["nope01", "nope02", "nope03", "nope04"]:
        print(f"GET /r/{missing} ->", request("GET", f"/r/{missing}")[0])
    print(f"Done. Created {len(codes)} short links and sent normal + error traffic.")


if __name__ == "__main__":
    main()
