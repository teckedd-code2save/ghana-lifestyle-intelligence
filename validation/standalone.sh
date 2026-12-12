#!/usr/bin/env bash
# Isolated Compose project. Only this script's disposable volumes are removed.
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="gli_check_$(date +%s)_$$"
export MILVUS_URI=http://milvus:19530 MILVUS_TOKEN="" MILVUS_COLLECTION=validation_standalone
export APP_PORT=18080 RESEARCH_POLL_SECONDS=1
compose() { docker compose --env-file /dev/null -f compose.yaml --profile vector "$@"; }
cleanup() {
  if [ "$?" != 0 ]; then compose logs --tail=80 milvus researcher app || true; fi
  compose down -v --remove-orphans
}
trap cleanup EXIT
compose up -d --build --wait --wait-timeout 240
compose ps
compose run --rm --no-deps -v "$PWD/validation:/checks:ro" app sh -ec '
  pip install -q "pytest>=8,<9" httpx2
  export VALIDATION_DATABASE_URL="$DATABASE_URL"
  export VALIDATION_MILVUS_URI=http://milvus:19530
  python -m pytest -p no:cacheprovider -q /checks/test_vector_stack.py
'
compose exec -T app python -m lifestyle_intelligence.ghana
compose exec -T app python -m lifestyle_intelligence.ghana
python validation/check_inventory.py
compose exec -T researcher python -m lifestyle_intelligence.reconcile
compose down
compose up -d --wait --wait-timeout 240
python validation/check_inventory.py
compose exec -T researcher python -m lifestyle_intelligence.reconcile
if [ -n "${VALIDATION_BROWSER:-}" ]; then
  python validation/workspace.py
fi
