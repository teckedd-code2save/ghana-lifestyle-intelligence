#!/bin/bash
set -eu
export PORT=17860
python deploy/serve.py &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for i in $(seq 1 120); do
  kill -0 "$pid"
  if curl -fs http://127.0.0.1:17860/health; then break; fi
  sleep 1
done
python - <<'PY'
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import json
base = 'http://127.0.0.1:17860'
assert 'Live Milvus search' in urlopen(base).read().decode()
result=json.load(urlopen(base+'/api/knowledge/search?q=a+place+to+listen+to+a+live+band&city=Accra'))
assert result['semantic_available']
assert any(x['record']['canonical_name']=='Zen Garden' and 'semantic' in x['retrieval_sources'] for x in result['results'][:3])
for path,method in [('/api/goals','GET'),('/api/claims','GET'),('/api/entities','POST'),('/docs','GET')]:
    try:
        urlopen(Request(base+path,method=method))
    except HTTPError as error:
        assert error.code==404
    else:
        raise AssertionError(path)
print('Live query and route restrictions passed')
PY
