import hashlib
import os
import time
import uuid

import functions_framework
from flask import jsonify
from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

import text_analysis as ta

ANALYSES_COLLECTION = "analyses"
REQUESTS_COLLECTION = "requests"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALGORITHM_VERSION = "1.0"

_db = None


def get_db():
    global _db
    if _db is None:
        _db = firestore.Client(database=os.environ.get("FIRESTORE_DB", "(default)"))
    return _db


def parse_analyses(raw):
    chosen = [part.strip().lower() for part in (raw or "").split(",") if part.strip()]
    if not chosen or "all" in chosen:
        return list(ta.All_Analyses)
    unknown = [a for a in chosen if a not in ta.All_Analyses]
    if unknown:
        raise ValueError(f"Unknown analyses {unknown}. Choose from words, starts, lengths or all.")
    return list(dict.fromkeys(chosen))


def as_pairs(pairs):
    return [{"word": word, "count": count} for word, count in pairs]


def build_record(data, sha256, filename, author, result, analysis_ms):
    return {
        "sha256": sha256,
        "filename": filename,
        "author": author,
        "size_bytes": len(data),
        "total_words": result["total_words"],
        "distinct_words": result["distinct_words"],
        "top_words": as_pairs(result["top_words"]),
        "sentence_starts": as_pairs(result["sentence_starts"]),
        "sentence_lengths": result["sentence_lengths"],
        "analysis_ms": round(analysis_ms, 1),
        "algorithm_version": ALGORITHM_VERSION,
    }


def select_results(record, analyses):
    results = {}
    if "words" in analyses:
        results["word_frequency"] = {
            "top_words": record["top_words"],
            "total_words": record["total_words"],
            "distinct_words": record["distinct_words"],
        }
    if "starts" in analyses:
        results["sentence_starts"] = record["sentence_starts"]
    if "lengths" in analyses:
        results["sentence_lengths"] = record["sentence_lengths"]
    return results


@functions_framework.http
def analyse(request):
    if request.method == "GET":
        return jsonify({
            "usage": "POST the text file as the request body",
            "example": "curl -X POST \"URL?analyses=words,starts,lengths&filename=Emma.txt\" --data-binary @Emma.txt",
            "analyses": list(ta.All_Analyses) + ["all"],
        })
    if request.method != "POST":
        return jsonify({"error": "Use POST"}), 405

    try:
        analyses = parse_analyses(request.args.get("analyses"))
    except ValueError as err:
        return jsonify({"error": str(err)}), 400

    data = request.get_data()
    if not data:
        return jsonify({"error": "The request body is empty: send the file with --data-binary @file.txt"}), 400
    if len(data) > MAX_UPLOAD_BYTES:
        return jsonify({"error": "File is larger than 10 MB"}), 413

    filename = (request.args.get("filename") or "upload.txt").strip()[:200]
    author = (request.args.get("author") or "").strip()[:100] or "Unknown"
    use_cache = request.args.get("cache", "on").lower() not in ("off", "false", "0", "no")

    start = time.perf_counter()
    sha256 = hashlib.sha256(data).hexdigest()
    doc_ref = get_db().collection(ANALYSES_COLLECTION).document(sha256)

    record = None
    if use_cache:
        snapshot = doc_ref.get()
        if snapshot.exists:
            record = snapshot.to_dict()

    if record is not None:
        cache_status = "hit"
    else:
        cache_status = "miss" if use_cache else "bypassed"
        analysis_start = time.perf_counter()
        result = ta.analyse_text(ta.decode_text(data))
        analysis_ms = (time.perf_counter() - analysis_start) * 1000
        record = build_record(data, sha256, filename, author, result, analysis_ms)
        try:
            doc_ref.create({**record, "analysed_at": firestore.SERVER_TIMESTAMP})
        except AlreadyExists:
            pass

    server_ms = round((time.perf_counter() - start) * 1000, 1)

    get_db().collection(REQUESTS_COLLECTION).document(uuid.uuid4().hex).set({
        "sha256": sha256,
        "filename": filename,
        "author": record.get("author", author),
        "cache_status": cache_status,
        "cache_hit": cache_status == "hit",
        "analyses": analyses,
        "server_ms": server_ms,
        "requested_at": firestore.SERVER_TIMESTAMP,
    })

    analysed_at = record.get("analysed_at")
    return jsonify({
        "filename": filename,
        "first_analysed_as": record["filename"],
        "author": record.get("author", author),
        "sha256": sha256,
        "size_bytes": record["size_bytes"],
        "cache": cache_status,
        "server_ms": server_ms,
        "original_analysis_ms": record["analysis_ms"],
        "analysed_at": analysed_at.isoformat() if analysed_at else None,
        "analyses": analyses,
        "results": select_results(record, analyses),
    })
