set -eu
kubectl --context kind-probe15 -n probe15 port-forward service/health 18080:80 &
pid=$!
trap 'kill "$pid" || true' EXIT
sleep 3
python3 - <<'PY'
import urllib.request as u
for path in ('/', '/health/ready', '/health/live'):
    with u.urlopen('http://127.0.0.1:18080'+path,timeout=10) as r:
        print('GET',path,r.status,r.reason, r.headers,r.read().decode())
PY

