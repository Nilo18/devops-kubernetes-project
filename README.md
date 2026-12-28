# Health probes on kind

Two stateless Spring Boot replicas, one internal HTTP Service and a disposable failure lab. Read [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) for the diagram, experiment design and defense notes. Open slides.html in a browser. Use arrow keys or print landscape.

## Local checks

Use JDK 25, Maven 3.9+, Python 3.10+ and a free port 18315. Run from this directory in PowerShell. On Windows make sure java and mvn use the same JDK. Internet access is needed for initial downloads.

    java -version
    mvn -v
    mvn clean package
    python smoke.py
    python -m pip install PyYAML
    python check.py

PyYAML is only needed for check.py. The smoke test starts and stops a private JVM. For a manual demo run java -jar target/health.jar and open http://localhost:8080/ and /health/ready and /health/live on that origin. Stop with Ctrl+C.

## Dedicated cluster

Use Docker Engine on Linux or Docker Desktop with a running Linux engine, kind and kubectl on PATH. Allow room for node and application images. Verify the server section of docker version. Stop if probe15 already exists. Use only your own disposable cluster. Keep this shell open. The application is built on the host. The client pulls busybox:1.37.

    docker version
    kind version
    kubectl version --client
    kind get clusters
    docker build -t health:lab1 .
    kind create cluster --name probe15 --wait 120s
    kind load docker-image health:lab1 --name probe15
    kubectl --context kind-probe15 apply -f namespace.yaml
    function Invoke-Lab { kubectl --context kind-probe15 -n probe15 @args }

Choose automatic OR manual steps on a fresh cluster. Complete the slow startup and forwarding checks after either route. Do not apply the whole lab directory. failure.yaml and recovered.yaml describe opposite states of the same object.

### Automatic measurements

    python -u experiments.py 2>&1 | Tee-Object cluster.txt

Review all lines and exit status. A timeout or command failure invalidates that stage. The script leaves the main Service running. Complete the port-forward check below. Retain cluster.txt, the port-forward output and HTTP response. Copy actual times into report section 4.1. The archived evidence is in evidence/. Use a new file for your own measurements.

### Manual equivalent

Run a second terminal with the same Invoke-Lab definition. In it watch Pods with Invoke-Lab get pods -w. Start each timer immediately before the stated action. Use Get-Date -Format o or a stopwatch. Record output with Start-Transcript -Path manual.txt and finish with Stop-Transcript.

    Invoke-Lab apply -f lab/client.yaml
    Invoke-Lab wait --for=condition=Ready pod/client --timeout=120s
    Invoke-Lab apply -f k8s/
    Invoke-Lab rollout status deployment/health --timeout=180s
    Invoke-Lab get all
    Invoke-Lab get deployments,pods,services -o wide --show-labels
    $pod = Invoke-Lab get pods -l app=health -o jsonpath='{.items[0].metadata.name}'
    Invoke-Lab describe pod $pod
    Invoke-Lab logs $pod
    function Show-Backends { Invoke-Lab get endpointslices -l kubernetes.io/service-name=health -o yaml }
    function Send-Sample { Invoke-Lab exec client -- wget -T 2 -qO- http://health/ }
    Show-Backends
    Send-Sample

Time apply through rollout completion. To see startup gating repeat the next command during initial creation using a Pod name from the watch. Observe started and ready changing from false, and compare with probe settings in describe. A fast start can hide the intermediate state.

    Invoke-Lab get pods -l app=health -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].started}{" "}{.status.containerStatuses[0].ready}{"\n"}{end}'

Drain exactly one Pod. Stop the timer when Ready is false and its EndpointSlice entry is no longer ready. Check restarts against the baseline. Repeat Show-Backends if propagation is pending.

    Invoke-Lab exec $pod -- touch /tmp/health15-drain
    Invoke-Lab wait --for=condition=Ready=false pod/$pod --timeout=60s
    Show-Backends
    Invoke-Lab describe pod $pod
    1..8 | ForEach-Object { Send-Sample }

Only the peer should answer. Time removal through Ready and endpoint return.

    Invoke-Lab exec $pod -- rm -f /tmp/health15-drain
    Invoke-Lab wait --for=condition=Ready pod/$pod --timeout=60s
    Show-Backends
    Invoke-Lab describe pod $pod
    Send-Sample

Watch events in the second terminal with Invoke-Lab get events -w. Measure from the first observed liveness failure to RESTARTS increasing. Capture the previous process immediately. Restore after one restart, or abort and delete the test workload if there is no restart within 180 seconds.

    Invoke-Lab apply -f lab/failure.yaml
    Invoke-Lab get pods -l app=isolated -w
    # Ctrl+C after first restart
    Invoke-Lab describe pod -l app=isolated
    Invoke-Lab logs deployment/isolated --previous
    Invoke-Lab get events --sort-by=.metadata.creationTimestamp
    Invoke-Lab delete -f lab/failure.yaml
    Invoke-Lab apply -f lab/recovered.yaml
    Invoke-Lab rollout status deployment/isolated
    Invoke-Lab delete -f lab/recovered.yaml

For replacement, run the following loop in another shell with Invoke-Lab and Send-Sample defined. Stop it with Ctrl+C after recovery.

    while ($true) { Get-Date -Format o; Send-Sample; Start-Sleep 1 }

Time deletion through a new name reaching Ready and two ready backends. Record any failed requests. Check stable restart counts twice.

    Invoke-Lab delete pod $pod --wait=false
    Invoke-Lab get pods -w
    # Ctrl+C when both new and surviving Pod are ready
    Show-Backends
    Invoke-Lab apply -f k8s/
    Invoke-Lab rollout status deployment/health
    Invoke-Lab get pods
    Start-Sleep 20
    Invoke-Lab get pods
    Send-Sample

### Slow startup for either route

The separate slow Deployment runs sleep 20 before starting Java. It has a distinct selector. Watch started, Ready, startup failures and restart counts. Expect startup failures during the delay, followed by Ready without a liveness restart. Record describe before deleting it.

    Invoke-Lab apply -f lab/startup.yaml
    Invoke-Lab get pods -l app=slow -w
    # Ctrl+C once Ready
    Invoke-Lab describe pod -l app=slow
    Invoke-Lab logs deployment/slow
    Invoke-Lab delete -f lab/startup.yaml

### Port-forward for either route

    Invoke-Lab port-forward service/health 18080:80

In another terminal run curl.exe -i http://127.0.0.1:18080/ and curl.exe -i http://127.0.0.1:18080/health/ready. Save the output. Stop forwarding with Ctrl+C.

### Cleanup and interruption

If interrupted, remove the drain file on the affected Pod as above and delete the isolated Deployment immediately. Stop if the other main Pod is unhealthy. These commands remove only the named lab resources. Delete the cluster only if you created it solely for this exercise. No namespace deletion is required.

    Invoke-Lab delete -f lab/failure.yaml --ignore-not-found
    Invoke-Lab delete -f lab/startup.yaml --ignore-not-found
    Invoke-Lab delete -f lab/client.yaml --ignore-not-found
    Invoke-Lab delete -f k8s/ --ignore-not-found
    kind delete cluster --name probe15

Rebuild and reload the image after Java changes on a fresh run. If a Pod reports ErrImageNeverPull check the tag and kind cluster name. For slow downloads use the manual route. To submit, push the local Git history to your own empty repository after reviewing the evidence and add its URL to the report.


## Linux reproduction

Build the JAR as above, or copy target/health.jar from the build machine. Run all commands under one account with access to the Docker daemon. Stop on any failure and check that the named cluster is new. The two shell scripts require Bash. Their output includes the startup timeline and real forwarded HTTP responses.

    set -e -o pipefail
    kind get clusters
    docker pull busybox:1.37
    docker build -t health:lab1 .
    kind create cluster --name probe15 --wait 300s
    kind load docker-image health:lab1 busybox:1.37 --name probe15
    kubectl --context kind-probe15 apply -f namespace.yaml
    python3 -u experiments.py 2>&1 | tee cluster.txt
    bash startup.sh 2>&1 | tee startup.txt
    bash forward.sh 2>&1 | tee forward.txt
    kubectl --context kind-probe15 -n probe15 get deployment/health service/health -o yaml > final.yaml
    kind delete cluster --name probe15

If running manually, check that kubectl config current-context returns kind-probe15 before port forwarding.
