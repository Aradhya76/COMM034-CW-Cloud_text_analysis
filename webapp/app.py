import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Flask, render_template, request

ANALYSE_URL = os.environ.get("ANALYSE_URL", "")
MAX_PARALLEL = 20
ANALYSIS_NAMES = {"words": "Word frequency (top 50)",
                  "starts": "Sentence start words (top 30)",
                  "lengths": "Sentence length statistics"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024


def author_from_filename(filename):
    stem = filename.rsplit(".", 1)[0]
    return stem.split(" - ", 1)[0].strip() if " - " in stem else ""


def call_analyse(job):
    started = time.perf_counter()
    try:
        response = requests.post(
            ANALYSE_URL,
            params={"analyses": ",".join(job["analyses"]), "filename": job["filename"],
                    "author": job["author"], "cache": job["cache"]},
            data=job["data"],
            headers={"Content-Type": "text/plain"},
            timeout=300,
        )
        response.raise_for_status()
        result, error = response.json(), None
    except (requests.RequestException, ValueError) as err:
        result, error = None, str(err)
    return {"filename": job["filename"], "result": result, "error": error,
            "round_trip_ms": round((time.perf_counter() - started) * 1000)}


@app.route("/")
def index():
    return render_template("index.html", analysis_names=ANALYSIS_NAMES, configured=bool(ANALYSE_URL))


@app.route("/analyse", methods=["POST"])
def analyse():
    analyses = [a for a in request.form.getlist("analyses") if a in ANALYSIS_NAMES]
    if not analyses:
        return render_template("index.html", analysis_names=ANALYSIS_NAMES, configured=bool(ANALYSE_URL),
                               error="Choose at least one analysis.")
    mode = "sequential" if request.form.get("mode") == "sequential" else "parallel"
    cache = "on" if request.form.get("use_cache") else "off"

    jobs = []
    for upload in request.files.getlist("files"):
        if upload and upload.filename:
            jobs.append({"filename": upload.filename, "author": author_from_filename(upload.filename),
                         "data": upload.read(), "analyses": analyses, "cache": cache})
    if not jobs:
        return render_template("index.html", analysis_names=ANALYSIS_NAMES, configured=bool(ANALYSE_URL),
                               error="Choose at least one .txt file.")

    started = time.perf_counter()
    if mode == "parallel":
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(jobs))) as pool:
            results = list(pool.map(call_analyse, jobs))
    else:
        results = [call_analyse(job) for job in jobs]
    wall_ms = round((time.perf_counter() - started) * 1000)

    ok = [r for r in results if r["result"]]
    summary = {
        "mode": mode, "cache": cache, "files": len(results), "wall_ms": wall_ms,
        "sum_ms": sum(r["round_trip_ms"] for r in results),
        "hits": sum(1 for r in ok if r["result"].get("cache") == "hit"),
        "misses": sum(1 for r in ok if r["result"].get("cache") != "hit"),
        "errors": len(results) - len(ok),
    }
    summary["speedup"] = round(summary["sum_ms"] / wall_ms, 2) if wall_ms else None
    chart = [{"label": r["filename"], "mean": r["result"]["results"]["sentence_lengths"]["mean"]}
             for r in ok if "sentence_lengths" in r["result"]["results"]]
    return render_template("results.html", results=results, summary=summary, analyses=analyses,
                           analysis_names=ANALYSIS_NAMES, chart=chart)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8080)
