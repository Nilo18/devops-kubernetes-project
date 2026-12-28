set -eu
k(){ kubectl --context kind-probe15 -n probe15 "$@"; }
k apply -f lab/startup.yaml
trap 'k delete -f lab/startup.yaml --ignore-not-found' EXIT
k wait --for=condition=PodScheduled pod -l app=slow --timeout=60s
for i in $(seq 1 45); do
  date -u +%FT%TZ
  k get pod -l app=slow -o 'custom-columns=NAME:.metadata.name,STARTED:.status.containerStatuses[0].started,READY:.status.containerStatuses[0].ready,RESTARTS:.status.containerStatuses[0].restartCount'
  if [ "$(k get pod -l app=slow -o jsonpath='{.items[0].status.containerStatuses[0].ready}')" = true ]; then break; fi
  sleep 2
done
k rollout status deployment/slow --timeout=120s
k describe pod -l app=slow
k logs deployment/slow
k get pod -l app=slow

