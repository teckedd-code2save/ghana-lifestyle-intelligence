# Standalone validation

Run `bash validation/standalone.sh` from an isolated checkout with Docker Compose and Python 3.11+. Leave ports 18080, 19530 and 9091 free. This builds the service images, runs real PostgreSQL and Milvus with etcd and MinIO, exercises equal-count drift and withdrawal, then imports the Ghana inventory twice. A separate worker must drain the queue. The script checks live HTTP semantic and budget searches and exact vector membership before and after recreating containers with retained volumes. It removes only the uniquely named validation project and its volumes on exit.

To include the browser checks, install Python Playwright and set `VALIDATION_BROWSER` to your Chrome executable before running the script. CI runs these checks, including a temporary approval in the disposable database. No production credentials are required.

# Reproduce the readiness checks

Use a disposable checkout on x86-64 Linux with Python 3.12 as a non-root user. Install Tesseract with English data, Poppler utilities and DejaVu Sans for the OCR cases. The local runner starts PostgreSQL and Milvus Lite on temporary loopback ports. Use an isolated machine because the temporary servers trust local clients. The first run fetches the embedding model.

~~~sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev,validation]'
DATABASE_URL="sqlite:///$(mktemp -d)/test.db" python -m pytest -q -rs
python validation/run_local.py
~~~

Check for skipped OCR tests. Unit tests stub vector search. The separate acceptance test uses real embeddings, a new SQL schema and a disposable vector collection. It checks approval, semantic-only retrieval, exclusion of an unrelated gallery, equal-count ID drift, repair through the worker, rejection, archival and deletion. For a separate local PostgreSQL and Milvus server set VALIDATION_DATABASE_URL (postgresql+psycopg) and VALIDATION_MILVUS_URI (HTTP) and run python -m pytest -q validation/test_vector_stack.py. These tests do not certify a hosted deployment.

## Import reviewed source material

Use trusted local files with permission to retain them. Install the same OCR dependencies as above. Run the command from the app environment against the intended database and a persistent MEDIA_DIR.

~~~sh
python -m lifestyle_intelligence.ingest_media menu.pdf --url https://example.org/menu --title 'Lunch menu'
~~~

The importer reads PNG, JPEG and up to five PDF pages, including OCR for pages without text. Limits are 10 MiB and 12,000 extracted characters. It stores the original by SHA-256 and creates a pending transcript. Repeating a URL and hash reuses its observation. Review the original before approving or creating prices. No remote upload, image embeddings or automatic promotion.

## Inspect or repair a dedicated collection

After the queue drains, run python -m lifestyle_intelligence.reconcile. Exit 0 means expected and actual ID sets match. A mismatch prints counts and exits 1. An unavailable collection produces an exception. Confirm both services use the same database, collection and model before using --repair. Repair queues differences and still reports the pre-repair mismatch. Let the worker drain and run again. This scans IDs into memory and cannot detect outdated vector content under an unchanged ID. Use semantic_reindex to rebuild after a model change into a fresh collection.

## Score frozen, paired search outputs

Run python -m lifestyle_intelligence.evaluate judgments.jsonl. Each line has a unique id, segment, grades keyed by canonical venue ID, and ordered engine and qloo arrays. Example schema only:

~~~json
{"id":"q001","segment":"accra-food","grades":{"venue-a":3,"venue-b":0},"engine":["venue-a"],"qloo":["venue-b","venue-a"]}
~~~

Pool both top tens plus independently known positives. Resolve duplicates, mask provider names, grade 0–3 and adjudicate disagreements. Grades 2 and 3 are relevant. Empty responses stay in the denominator. Keep no-answer queries in a separate abstention set. The scorer reports nDCG@10, pooled Recall@10, Precision@5, MRR@10, empty rate and a paired bootstrap interval on the mean nDCG difference. It does not collect Qloo responses or decide release readiness.
