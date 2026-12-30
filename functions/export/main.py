import os
from datetime import datetime, timezone

import functions_framework
from google.cloud import bigquery, firestore

DATASET = os.environ.get("BQ_DATASET", "text_analytics")
firestore_client = firestore.Client(database=os.environ.get("FIRESTORE_DB", "(default)"))
bigquery_client = bigquery.Client()


def get_last_date(table, date_column):
    sql = f"SELECT MAX({date_column}) AS last_date FROM {DATASET}.{table}"
    row = list(bigquery_client.query(sql).result())[0]
    return row.last_date or datetime(1970, 1, 1, tzinfo=timezone.utc)


def get_new_documents(collection, date_field, last_date):
    is_new = firestore.FieldFilter(date_field, ">", last_date)
    documents = firestore_client.collection(collection).where(filter=is_new).stream()
    return [document.to_dict() for document in documents]


def make_file_row(book):
    lengths = book["sentence_lengths"]
    return {
        "sha256": book["sha256"],
        "filename": book["filename"],
        "author": book["author"],
        "total_words": book["total_words"],
        "sentence_count": lengths["count"],
        "mean_sentence_length": lengths["mean"],
        "median_sentence_length": lengths["median"],
        "stdev_sentence_length": lengths["stdev"],
        "analysed_at": book["analysed_at"].isoformat(),
    }


def make_word_rows(book):
    rows = []
    for item in book["top_words"]:
        rows.append({"filename": book["filename"], "author": book["author"],
                     "list_name": "top words", "word": item["word"], "frequency": item["count"]})
    for item in book["sentence_starts"]:
        rows.append({"filename": book["filename"], "author": book["author"],
                     "list_name": "sentence starts", "word": item["word"], "frequency": item["count"]})
    return rows


def make_request_row(entry):
    return {
        "filename": entry["filename"],
        "cache_status": entry["cache_status"],
        "server_ms": entry["server_ms"],
        "requested_at": entry["requested_at"].isoformat(),
    }


def load_rows(table, rows):
    if rows:
        settings = bigquery.LoadJobConfig(write_disposition="WRITE_APPEND", autodetect=False)
        bigquery_client.load_table_from_json(rows, f"{DATASET}.{table}", job_config=settings).result()


@functions_framework.http
def export_to_bigquery(request):
    started_at = datetime.now(timezone.utc)
    message = request.get_json(silent=True) or {}

    new_books = get_new_documents("analyses", "analysed_at", get_last_date("files", "analysed_at"))
    new_requests = get_new_documents("requests", "requested_at", get_last_date("requests", "requested_at"))

    word_rows = []
    for book in new_books:
        word_rows.extend(make_word_rows(book))

    load_rows("words", word_rows)
    load_rows("files", [make_file_row(book) for book in new_books])
    load_rows("requests", [make_request_row(entry) for entry in new_requests])

    run = {
        "started_at": started_at.isoformat(),
        "trigger": message.get("trigger", "manual"),
        "files_loaded": len(new_books),
        "requests_loaded": len(new_requests),
    }
    load_rows("pipeline_runs", [run])
    return run
