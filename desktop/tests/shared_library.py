"""Read-only comparison of two desktop forwards. Requires Python 3.9+."""
import argparse
import hashlib
import http.client
import json
import re


def request(port, path, query=None, status=200):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    headers = {"Origin": f"http://127.0.0.1:{port}"}
    if query:
        headers["Content-Type"] = "application/json"
    if status == 206:
        headers["Range"] = "bytes=0-4095"
    try:
        conn.request("POST" if query else "GET", path,
                     json.dumps(query) if query else None, headers)
        response = conn.getresponse()
        if response.status != status:
            raise RuntimeError(f"{path} returned {response.status}, expected {status}")
        if status == 403:
            return
        if status == 206:
            data = response.read(4097)
            if len(data) != 4096 or not response.getheader("Content-Range", "").startswith("bytes 0-4095/"):
                raise RuntimeError("Unexpected media range")
            return hashlib.sha256(data).hexdigest()
        return json.load(response)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8092)
    parser.add_argument("--speech", required=True)
    parser.add_argument("--film", type=int)
    args = parser.parse_args()
    port = args.port
    if not 1024 <= port <= 65535 or not args.speech.strip():
        parser.error("Supply a desktop port and a nonempty speech query")
    info = request(port, "/desktop/status")
    if (info.get("type") != "memorylens-library" or info.get("protocol") != 1
            or not re.fullmatch("[0-9a-f]{32}", info.get("library", ""))):
        parser.error("Incompatible desktop endpoint")
    request(port, "/api/settings", status=403)
    results = request(port, "/api/vision/search", {"speech": args.speech, "limit": 5})
    sample = [info["library"]]
    for item in results["results"][:5]:
        if item.get("media_id") and item.get("moments"):
            sample.append((int(item["media_id"]), item["moments"][0]))
    if len(sample) == 1:
        parser.error("Choose a query with a playable speech match")
    sample.append(request(port, f"/api/media/{sample[1][0]}/video", status=206))
    if args.film is not None:
        films = request(port, "/api/memories")
        if not any(f["id"] == args.film and f["status"] == "READY" for f in films):
            parser.error("Choose a finished film")
        sample.append(request(port, f"/api/memories/{args.film}/file", status=206))
    print("Comparison digest", hashlib.sha256(json.dumps(sample).encode()).hexdigest())


if __name__ == "__main__":
    main()
