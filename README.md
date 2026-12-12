# COMM034 Cloud Text Analysis

An event-driven, serverless text analysis service on Google Cloud (region `europe-west2`).

| Part | Where | What it does |
|------|-------|--------------|
| A1 | `functions/analyse/text_analysis.py` | Word frequency (top 50, Figure 1 stop words removed), sentence start words (top 30), sentence length mean/median/standard deviation |
| A2 | `functions/analyse/main.py` | HTTP-triggered Cloud Run function; `?analyses=words,starts,lengths` picks any combination |
| A3 | `webapp/` | Flask app on Cloud Run; uploads many files and analyses them in parallel (one function instance per file) |
| A4 | `functions/analyse/main.py` | SHA-256 of the file bytes is the Firestore document ID; repeat files are served from the cache |
| A5 | `functions/export/main.py`, `webapp/` `/report` | Hourly Cloud Scheduler job (plus a manual button) loads new Firestore records into BigQuery; the report page queries BigQuery live |
| A6 | `terraform/` | Modular, parameterised Terraform that deploys and destroys everything |

## Tests
```
cd functions/analyse && python3 -m unittest -v          # A1 algorithm tests
cd ../.. && NOVELS_DIR=~/novels python3 -m unittest discover -s tests -v   # functions + web app (needs the requirements installed)
```

## Deploy with Terraform
```
cd terraform
cp terraform.tfvars.example terraform.tfvars   # then put your project ID in it
terraform init
terraform apply
terraform destroy                              # removes everything
```

## Cache timing evidence (A4)
```
python3 scripts/cache_timing.py "$ANALYSE_URL" ~/novels/*.txt
```
