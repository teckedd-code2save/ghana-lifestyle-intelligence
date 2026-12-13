# Ghana Lifestyle Intelligence

A standalone workspace for researching Ghanaian places, reviewing evidence and searching a source-backed inventory. PostgreSQL stores the records; Milvus supports semantic search. This project is being developed alongside Unstressed, which continues to use Qloo.

**New here? Start with [Setup and use](docs/getting-started.md)** for a complete fresh-clone walkthrough, a first research run, review, search, indexing checks and troubleshooting.

Already running? Open the [hosted workspace](https://ghana.128-140-12-62.sslip.io/) or the [user guide](docs/workspace.md). The hosted workspace is private: its owner can find `WORKSPACE_PASSWORD` in the GroundControl deployment's Environment panel; the username is `edward`.

## Run locally

Install Git, Docker Engine or Docker Desktop, and Docker Compose v2. Start Docker, then:

```sh
git clone https://github.com/teckedd-code2save/ghana-lifestyle-intelligence.git
cd ghana-lifestyle-intelligence
docker compose --profile vector up --build -d --wait
docker compose exec -T app python -m lifestyle_intelligence.ghana
```

Open <http://127.0.0.1:8000>. The first model download and indexing take additional time; a running web page alone does not mean semantic search is ready. Follow the [verification steps](docs/getting-started.md#4-check-the-index-and-search) before relying on it. The local Compose service binds to loopback and is intended for a trusted local machine. See the [deployment guide](docs/deployment-and-distribution.md) before exposing anything publicly.

## Know what you are looking at

Research produces **candidates**, not automatically verified facts or new places. Review evidence against its source. Approving evidence queues it for indexing; adding a place or structured menu item is a separate operation. Coverage describes what this inventory contains, not everything available in Ghana. See the [workflow and current limitations](docs/getting-started.md#5-research-review-and-add-knowledge).

## Further reference

- [Setup, daily workflow and troubleshooting](docs/getting-started.md)
- [Workspace user guide](docs/workspace.md)
- [API and consumer integration](docs/consumer-integration.md)
- [Deployment and recovery](docs/deployment-and-distribution.md)
- [Architecture and evaluation](docs/architecture.md) · [Research worker](docs/researcher.md) · [Knowledge model](docs/knowledge-model.md)
- [Validation and tests](validation/README.md)

The [snapshot workspace](docs/snapshot-workspace.md) and single-container search distribution are separate alternatives; they are not the full research stack above and do not share its database automatically.
