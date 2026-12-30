import os
import time
from concurrent.futures import ThreadPoolExecutor

import google.auth.transport.requests
import google.oauth2.id_token
import requests
from flask import Flask, redirect, render_template, request, url_for
from google.cloud import bigquery

ANALYSE_URL = os.environ.get("ANALYSE_URL", "")
EXPORT_URL = os.environ.get("EXPORT_URL", "")
DATASET = os.environ.get("BQ_DATASET", "text_analytics")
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


QUERIES = {
    "cache": f"""
        SELECT cache_status, COUNT(*) AS requests, ROUND(AVG(server_ms), 1) AS average_ms
        FROM {DATASET}.requests
        GROUP BY cache_status
        ORDER BY average_ms""",
    "authors": f"""
        SELECT author, COUNT(*) AS books, SUM(total_words) AS words,
               ROUND(SUM(total_words) / SUM(sentence_count), 2) AS words_per_sentence
        FROM {DATASET}.files
        GROUP BY author
        ORDER BY words_per_sentence DESC""",
    "words": f"""
        SELECT word, SUM(frequency) AS total
        FROM {DATASET}.words
        WHERE list_name = 'top words'
        GROUP BY word
        ORDER BY total DESC
        LIMIT 20""",
    "runs": f"""
        SELECT started_at, trigger, files_loaded, requests_loaded
        FROM {DATASET}.pipeline_runs
        ORDER BY started_at DESC
        LIMIT 10""",
}


@app.route("/report")
def report():
    client = bigquery.Client()
    data = {}
    for name, sql in QUERIES.items():
        data[name] = [dict(row) for row in client.query(sql).result()]
    return render_template("report.html", data=data)


@app.route("/pipeline", methods=["POST"])
def run_pipeline():
    token = google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), EXPORT_URL)
    response = requests.post(EXPORT_URL, json={"trigger": "manual"},
                             headers={"Authorization": f"Bearer {token}"}, timeout=300)
    response.raise_for_status()
    return redirect(url_for("report"))


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8080)
