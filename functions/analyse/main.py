import time

import functions_framework
from flask import jsonify

import text_analysis as ta

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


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

    start = time.perf_counter()
    result = ta.analyse_text(ta.decode_text(data), analyses)
    server_ms = round((time.perf_counter() - start) * 1000, 1)

    results = {}
    if "words" in analyses:
        results["word_frequency"] = {"top_words": as_pairs(result["top_words"]),
                                     "total_words": result["total_words"],
                                     "distinct_words": result["distinct_words"]}
    if "starts" in analyses:
        results["sentence_starts"] = as_pairs(result["sentence_starts"])
    if "lengths" in analyses:
        results["sentence_lengths"] = result["sentence_lengths"]

    return jsonify({
        "filename": (request.args.get("filename") or "upload.txt")[:200],
        "size_bytes": len(data),
        "server_ms": server_ms,
        "analyses": analyses,
        "results": results,
    })
