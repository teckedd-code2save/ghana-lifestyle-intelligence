# Deployment and operations

## Open the private app

[The deployed workspace](https://ghana-intelligence.createdliving1000.chatgpt.site) uses owner-only sign-in. Keep that policy in place. Its worker trusts the hosting access boundary and shares one database across the allowed audience. The custom request header on writes is a browser safeguard, not a user identity.

The deployed worker serves HTML, styles, JavaScript and its own API. The DB binding points to D1 tables `submissions` and `decisions`. The checked-in seed is separate from owner records. Download the JSON in Coverage before upgrades. This is an inspection export, not an automated restore or synchronization mechanism. Keep it out of Git.

### Rebuild and test the private distribution

Use Linux x86-64, Python 3.12 as a non-root user, Node 24 and network access for the initial model download. Use a clean checkout.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev,validation]'
python edge/export.py
cd edge
node build.mjs
node test.mjs
PORT=18080 node preview.mjs
```

Open http://127.0.0.1:18080. The preview uses in-memory SQLite and loses edits when stopped. The exporter creates its own temporary inventory, binds Milvus Lite to loopback and fails on any vector ID mismatch. The generated inventory is ignored by Git. The test exercises source validation, duplicates, review, filtering, archive, reopen and export with temporary data.

For release, keep the existing private Site identity, D1 binding and migration history. Copy the edge sources, generated inventory and drizzle directory into the Site checkout and copy `src/lifestyle_intelligence/static` as `static`. Run the build and tests there. Package the Worker module at `dist/server/index.js` with the hosting manifest and migrations. Publish to the existing owner-private project. Verify the sign-in boundary, Coverage and both searches from the README. Roll back by deploying the previous known-good version against a compatible schema. Never edit a previously applied migration.

## Start the full service

Use Docker Compose v2. Reserve local ports 8000, 19530 and 9091. Set APP_PORT in the shell to change the HTTP port. For a new long-lived installation, store random, URL-safe POSTGRES_PASSWORD and MINIO_ROOT_PASSWORD values in a private environment file outside version control. Changing these strings alone does not rotate an existing database password.

```bash
docker compose --profile vector config -q
docker compose --profile vector up -d --build --wait
docker compose exec -T app python -m lifestyle_intelligence.ghana
docker compose --profile vector ps
curl -fsS http://127.0.0.1:8000/api/knowledge/index-status
```

Initial downloads include the containers and multilingual model. The database and media volumes persist across restarts. Import again to verify zero new records. Inspect any conflicts manually. Without the vector profile, research and SQL search can run but vector jobs will retry and fail unless MILVUS_URI identifies a reachable compatible service.

| Setting | Operational effect |
| --- | --- |
| APP_PORT | Host loopback HTTP port, default 8000 |
| MILVUS_URI, MILVUS_TOKEN | Same dedicated target for the API and worker. Default internal address is http://milvus:19530. |
| MILVUS_COLLECTION | Keep separate per environment and model revision. |
| SEMANTIC_MIN_COSINE | Candidate similarity floor. Default 0.35. Tune on held-out queries. |
| RESEARCH_POLL_SECONDS | Worker idle delay, default three seconds. |
| MEDIA_DIR, FASTEMBED_CACHE_PATH | Compose mounts /data/media and /data/models. Preserve originals and rebuild the model cache if necessary. |

The stock Compose API trusts its caller. Do not expose the ports to the internet. For remote administration use an authenticated tunnel to loopback. Before a shared release add role enforcement, request quotas, controlled research egress, schema migrations and monitoring. Restrict secrets to the runtime. Keep PostgreSQL, Milvus, etcd and MinIO private.

## Run a read-only search container

This option is for an isolated CPU host with temporary disk. Build from the repository root on Linux x86-64. It downloads model weights at build time. The non-root process creates a password-protected PostgreSQL instance on loopback, runs Milvus Lite, imports the public seed and audits membership before accepting traffic. It rejects administrative routes and writes. A restart rebuilds the seed. Do not use it to store user work.

```bash
docker build -f deploy/Dockerfile -t ghana-query .
docker run -d --name ghana-query -p 127.0.0.1:7860:7860 ghana-query
docker logs -f ghana-query
```

Leave the log stream with Ctrl-C. In another shell run `python3 validation/check_inventory.py http://127.0.0.1:7860`. Use port 7860 and GET /health for a private container host. Keep exactly one process per container. Run `bash deploy/smoke.sh` in the Python validation environment for an equivalent process check without Docker. Stop your test container with `docker stop ghana-query`.

## Diagnose a problem

| Symptom | First check | Action |
| --- | --- | --- |
| Blank web inventory | Sign-in and GET /api/knowledge/coverage | Check the owner account and D1 binding. In Compose, run the import and check conflicts. |
| Health passes but search is degraded | Inspect semantic_available and individual method labels | Check the model download, endpoint, credentials, disk and collection. Restart the affected process after fixing configuration. |
| Queue stops draining | Run the commands below | Resolve the underlying error before retry. A retry is allowed only for a failed job. |
| A listing is missing | Inspect review state, active status, branch and filters | Reopen decisions in the private app. In Compose, verify the source before explicitly reactivating an archived entity. |
| Research returns little evidence | Inspect the run summary and provider responses | Review a permitted source manually. A blocked page supplies no facts. |

```bash
docker compose --profile vector logs --tail=100 researcher app milvus
curl -fsS 'http://127.0.0.1:8000/api/knowledge/index-jobs?status=failed'
docker compose exec -T researcher python -m lifestyle_intelligence.reconcile
```

Use `curl -fsS -X POST "http://127.0.0.1:8000/api/knowledge/index-jobs/$JOB_ID/retry"` with the failed job ID. For missing or extra IDs, confirm the collection is dedicated to this database, then run the audit with `--repair`. It reports the pre-repair difference and may exit 1. Wait for the queue to drain and rerun without the flag. A healthy audit reports zero missing and extra IDs.

## Back up and recover Compose

Pause edits and take a consistent offline copy of PostgreSQL and media together. Run from a trusted shell, outside any deployment in progress. Choose a new private backup directory. Copy it to protected off-host storage.

```bash
set -eu
umask 077
backup="$HOME/ghana-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -m 700 "$backup"
git rev-parse HEAD > "$backup/revision"
docker compose stop researcher app
trap 'docker compose --profile vector start app researcher' EXIT
docker compose exec -T postgres pg_dump -U lifestyle -Fc lifestyle > "$backup/database.dump"
docker compose cp app:/data/media "$backup/media"
docker compose exec -T postgres pg_restore -l < "$backup/database.dump" > "$backup/contents"
docker compose --profile vector start app researcher
trap - EXIT
```

Restore only into an empty, isolated project on a separate host with the recorded revision. Keep all writers stopped during restore. Point to a **new** dedicated Milvus collection. Use an unused local port if needed. Set backup to the directory containing the dump and media.

```bash
export COMPOSE_PROJECT_NAME=ghana_restore
export MILVUS_COLLECTION=ghana_restore_01
docker compose --profile vector up -d --wait postgres etcd minio milvus
docker compose exec -T postgres pg_restore -U lifestyle -d lifestyle --no-owner --exit-on-error < "$backup/database.dump"
docker compose create app
docker compose cp "$backup/media/." app:/data/media/
docker compose --profile vector up -d --build --wait
docker compose exec -T app python -m lifestyle_intelligence.semantic_reindex
```

Wait for the worker, rerun the audit, compare record counts to the backup and inspect a source file and a known query. Rehearse before relying on this procedure. The CI restart test verifies volume persistence only. It does not exercise a full disaster recovery.

## GroundControl deployment

Use compose.server.yaml for the complete authenticated workspace on the approved primary host. This file starts Milvus without a profile, keeps the vector and database ports internal, and publishes HTTP on 127.0.0.1:8146 for the reverse proxy. Generate POSTGRES_PASSWORD, MINIO_ROOT_PASSWORD and WORKSPACE_PASSWORD through GroundControl. The seeded inventory imports idempotently on app start. Persistent volumes retain review decisions and research evidence.

The initial deployment attempt on December 13, 2026 reserved deployment 23 but stopped during creation_preflight with an uncertain result. No runtime configuration or public endpoint was recorded. Inspect that target and any prepared files before recovery. Reusing the original operation key returns the recorded operation. Do not create another target to bypass an uncertain outcome.

After recovery, check all containers, then authenticate to the workspace and run a research topic. Confirm source findings, pending claims, a menu or booking link, named coverage, live semantic retrieval and vector membership. The automated tests use temporary infrastructure. They do not establish successful remote research on this host.

Creation diagnosis found that the two custom services lacked explicit registry image names. The server Compose file now names both GHCR images for GroundControl delivery. The primary host has 4 GB RAM and also runs other applications. Service memory and CPU limits bound this staging workload, and embeddings use two CPU threads. Monitor memory, restarts and response time during acceptance. No capacity upgrade or change to other deployments is part of this release.

## Verified staging release

The full service is available at https://ghana.128-140-12-62.sslip.io/ on the existing primary host. The initial prepared registration was repaired after inspecting the directory, reserved identity, unused port and generated environment file. A backup of the original registration is retained under .groundcontrol/registration.before.json. No application database volume was replaced.

GroundControl source operation cmxlt7vh80005oqhfjjpcoecj completed successfully from main at dd8568c1d076b2cdfe1803fbf6ca03010be01550. All six services were running, with app, PostgreSQL and Milvus healthy. HTTPS /health returned 200 and the protected root returned 401. Live semantic retrieval found Zen Garden for a live-band query. The ID audit reported 24 expected, 24 actual, zero missing and zero extra vectors. The first real research run inspected five sources and produced 66 extracted link/price candidates with four failed requests.

Generated credentials were imported into GC's encrypted default Environment profile with version history, preserving the existing values. The workspace username is edward. The initial root probe returned 401 while authentication was checked. The current entry page is a public sign-in landing page. The /workspace route and all data routes require authentication. Use /health and authenticated semantic checks to assess service operation.
