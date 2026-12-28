# How the health lab works

The question is simple. If one copy of our Java program stops taking work, can users still reach another copy? Spring reports its state over HTTP. Kubernetes decides what to do with those answers.

## Follow a request

    Git source → Maven → target/health.jar → Docker image → kind node
    Deployment health → ReplicaSet → Pod A and Pod B
                                       ↑         ↑
    client → health:80 (ClusterIP) → A:8080 or B:8080
                selector app=health
                EndpointSlice lists A and B with readiness flags

    kubelet → HTTP probes on each Pod directly
    Deployment isolated → separate ReplicaSet → test Pod (app=isolated)

A Pod is a unit Kubernetes schedules. Here it contains one Java container. A Deployment describes the desired version and number of copies. Its ReplicaSet maintains that count. A Service is a stable name and virtual IP. Pod addresses can change during replacement. The Service selector matches the template labels, and the named target port http resolves to 8080. EndpointSlices supply backend addresses and conditions to the routing layer. They are data about routing, not an extra network hop.

## Read the files in this order

* pom.xml keeps the starter's Spring Boot 4.2.1, Java 25, MVC and test starter. Lombok was unused. Maven packages a runnable JAR.
* src/main/java/com/kubernetes/health/HealthApplication.java starts Spring. HealthController.java returns the host name so you can identify the answering Pod. It reads Spring's ApplicationAvailability. A temporary marker simulates draining one instance. It contains no user data, and no HTTP route can trigger a failure. src/main/resources/application.properties names the app.
* src/test/.../HealthApplicationTests.java tests Spring states with a mock. smoke.py runs the real JAR on loopback with a private temporary directory. check.py checks YAML relationships and Python syntax. It cannot validate the Kubernetes API.
* Dockerfile wraps the JAR in a Java 25 runtime. USER 10001 runs Java without root. .dockerignore restricts build inputs and .gitignore keeps Maven output and IDE files out of Git.
* namespace.yaml sets the lab boundary. k8s/deployment.yaml defines the two copies. Each requests 0.1 CPU and 192 MiB for scheduling. The limits of one CPU and 512 MiB bound local use. These are starting estimates. Check events for memory kills before blaming a probe. k8s/service.yaml provides cluster-only access.
* lab/client.yaml gives us a real internal client for an hour. lab/failure.yaml breaks only the isolated liveness path. lab/recovered.yaml restores it. experiments.py runs the sequence and prints status, events, previous logs, timings and HTTP samples.
* README.md gives the exact commands. evidence/ holds build, local server, HTTP, static and Docker output. Report.docx and slides.html are the Georgian report and presentation.

## Build and run

Maven turns Java into a JAR with mvn clean package. Docker builds a reusable filesystem and startup command with docker build -t health:lab1 . . The tag identifies this lab version. kind create cluster --name probe15 creates a Kubernetes node in Docker. Its image store is separate. Use kind load docker-image health:lab1 --name probe15 because imagePullPolicy Never requires the image on the node.

After applying namespace.yaml, kubectl apply -f k8s/ submits the desired objects. Use the context and namespace in README for every command. get shows current state, describe explains recent changes, logs shows application output and rollout status waits for the new version. port-forward service/health 18080:80 connects localhost to a selected Pod. It can stop when that Pod disappears. Use the BusyBox client for Service routing evidence. delete -f removes the objects described by a file.

## Three different questions

| Check | Question | Decision |
|---|---|---|
| Startup | Has Spring reached a live state? | Try /health/live every 3 s, up to 30 misses. Other probes wait for one success. |
| Readiness | Is Spring accepting traffic and is the drain marker absent? | Check /health/ready every 3 s. Two misses remove eligibility. One success restores it. |
| Liveness | Can the server respond and does Spring consider itself live? | Check /health/live every 5 s. Three consecutive misses trigger a container restart. |

Each timeout is 2 s, allowing short pauses on a laptop. Readiness reacts faster because withdrawing traffic is less disruptive than killing Java. Startup has roughly 90 s for a cold JVM. The settings are design choices. Scheduling, termination grace, network propagation and polling change observed times.

## Evidence and experiments

Maven recorded one passing test and a successful package in 1 min 23 s including downloads. Spring logged 2.117 s to start. The first successful local readiness sample was 2.869 s after the launcher started. Those clocks cover different work. The original Windows Docker Desktop attempt failed (docker.txt). A separate Debian 12 VM on D ran Docker Engine 28.5.2, kind 0.30.0 and Kubernetes 1.34.0. We rebuilt the JAR from the same source (rebuild.txt), built health:lab1 and measured Spring startup at 6.608 s in a standalone container. The VM had four virtual CPUs and 5500 MiB RAM. The node became ready after 29 s according to kind.txt. That is cluster creation time, separate from application rollout.

| Single run | Result | What the observation means |
|---|---:|---|
| Rollout | 19.87 s | Apply to rollout completion. Both ready endpoints were confirmed at 20.43 s. |
| Readiness loss | 6.07 s | health-86f84447b7-cghq5 stayed Running with zero restarts. All eight responses came from health-86f84447b7-vp8qt. |
| Readiness return | 2.22 s | The endpoint returned and health-86f84447b7-cghq5 answered a new request. |
| Liveness | 14.83 s | Three 404 events. Restart count went from 0 to 1 on isolated-6cd4ffc8cc-995sf. |
| Replacement | 20.96 s | health-86f84447b7-j8mqr joined the surviving replica. No failures in 14 sampled requests. |
| Final state | 2/2 | Restart counts were stable across 20 s. All three forwarded routes returned 200. |

Read evidence/cluster.txt for the chronological record. Look for the timing labels and the surrounding Pod and EndpointSlice rows. The event age shown by kubectl is rounded. The experiment timer starts when the client first observes a liveness failure. It includes polling overhead. A successful request after recovery confirms that the returned backend can actually serve requests.

The script startup.sh applies lab/startup.yaml and records the slow Pod timeline in evidence/startup.txt. forward.sh tests the Service port-forward (forward.txt). Both are Bash helpers. evidence/final.yaml is a server snapshot, not an input manifest. The initial desktop failure is historical. Use environment.txt, image.txt, kind.txt and session.txt to verify the successful environment.

1. **Startup and rollout.** Watch started, ready and restarts during apply. Time until rollout status finishes. Expect two ready Pods and HTTP 200. The extra slow Pod waits 20 s before starting Java. The startup check failed 11 times while the server was offline. The Pod reached Ready with zero restarts. This run shows the startup gate in action.
2. **Readiness loss.** Record names and restart counts. Create /tmp/health15-drain in A. Wait for Ready=False and exclusion from ready endpoints. Send eight fresh requests through health. Expect only B, with A still Running. Locally the marker produced 503 for ready and 200 for live. A direct GET / can still work because routing is enforced outside Spring.
3. **Recovery.** Remove the marker. Wait for Ready=True and endpoint return. Repeat requests and compare counts. Local readiness returned 200. A single response from B cannot prove A is absent. Inspect EndpointSlice conditions too.
4. **Liveness.** Apply the isolated fault and watch events. The startup path remains valid. The local /missing response was 404. In kind time the first observed liveness failure to a higher restart count. Read previous logs, delete the bad Deployment immediately and create the corrected one. Wait for Ready and remove it. Recreating it resets its identity, so capture the count first.
5. **Replacement.** Sample the Service while deleting A. Compare old and new names, time until the replacement is ready with two eligible endpoints, and count failures. B should serve traffic. Stale routes, existing connections or an overloaded B can still cause brief failures. Sparse samples cannot prove zero downtime.
6. **Final check.** Reapply the healthy manifests. Compare restart counts over 20 seconds and repeat an HTTP request. Save the transcript before cleanup. The script includes command and polling overhead, so times are observations rather than exact internal controller times.

## Oral defense

**Who actually creates a replacement?** The ReplicaSet controller reconciles its Pod count. The scheduler picks a node and the kubelet starts the container.

**Why not restart every unready Pod?** A temporary overload can clear. Restarting reduces capacity and can make the overload worse.

**Can a Running Pod be unready?** Yes. Running describes execution. Ready is a condition about serving work.

**What proves the labels match?** Compare the Deployment selector, template and Service selector in YAML, then compare live Pod names with EndpointSlice targetRef values.

**Why keep a second Deployment?** A wrong liveness path in the main template could affect every new copy. The isolated label keeps it outside the Service.

**What if both copies fail readiness?** The Service keeps its address but has no ready backend. Requests can fail.

**Why not use a database check for liveness?** Restarting Java cannot repair a shared database. This application has no database.

**What did you actually prove?** The JAR handles controlled state changes and the manifests agree on labels and ports. The live kind run also confirmed traffic exclusion, re-entry, one isolated restart and replacement. It does not establish continuous availability under load.
