import csv
import json
import os
import statistics
import sys
import urllib.parse
import urllib.request

REPEATS = 3


def send_book(url, data, filename, cache):
    query = urllib.parse.urlencode({"filename": filename, "cache": cache, "analyses": "all"})
    request = urllib.request.Request(f"{url}?{query}", data=data, method="POST",
                                     headers={"Content-Type": "text/plain"})
    with urllib.request.urlopen(request, timeout=300) as response:
        answer = json.loads(response.read())
    return answer["server_ms"], answer["cache"]


def main():
    if len(sys.argv) < 3:
        sys.exit("usage: python3 scripts/cache_timing.py ANALYSE_URL file1.txt [file2.txt ...]")
    url, paths = sys.argv[1].rstrip("/"), sys.argv[2:]
    width = max(len(os.path.basename(path)) for path in paths)
    rows = []

    print(f"{'File':<{width}}  {'Size (KB)':>9}  {'Analysed (ms)':>13}  {'Cached (ms)':>11}  {'Speed-up':>8}")
    for path in paths:
        name = os.path.basename(path)
        with open(path, "rb") as book_file:
            data = book_file.read()
        send_book(url, data, name, "on")
        analysed_runs = [send_book(url, data, name, "off") for _ in range(REPEATS)]
        cached_runs = [send_book(url, data, name, "on") for _ in range(REPEATS)]
        assert all(status == "hit" for _, status in cached_runs), "expected cache hits"
        analysed = statistics.median(ms for ms, _ in analysed_runs)
        cached = statistics.median(ms for ms, _ in cached_runs)
        row = {"file": name, "size_kb": round(len(data) / 1024), "analysed_ms": analysed,
               "cached_ms": cached, "speed_up": round(analysed / cached, 1)}
        rows.append(row)
        print(f"{name:<{width}}  {row['size_kb']:>9}  {analysed:>13.1f}  {cached:>11.1f}  {row['speed_up']:>7.1f}x")

    total_analysed = sum(row["analysed_ms"] for row in rows)
    total_cached = sum(row["cached_ms"] for row in rows)
    print(f"{'All files':<{width}}  {sum(row['size_kb'] for row in rows):>9}  {total_analysed:>13.1f}  "
          f"{total_cached:>11.1f}  {total_analysed / total_cached:>7.1f}x")

    with open("cache_timing.csv", "w", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
