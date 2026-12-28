"""Run once on a fresh, dedicated kind cluster after loading the image."""
import json
import subprocess
import time

def k(*args, quiet=False):
    result = subprocess.run(["kubectl", "--context=kind-probe15", "-n", "probe15",
                             "--request-timeout=200s", *args], text=True,
                            stdout=subprocess.PIPE, stderr=None)
    if not quiet or result.returncode:
        print(time.strftime("%H:%M:%S"), *args, result.stdout, flush=True)
    result.check_returncode()
    return result.stdout

def get(resource, *args):
    return json.loads(k("get", resource, *args, "-o", "json", quiet=True))

def pods(label="health"):
    return [p for p in get("pods", "-l", "app="+label)["items"]
            if not p["metadata"].get("deletionTimestamp")]

def name(p):
    return p["metadata"]["name"]

def status(p):
    return (p["status"].get("containerStatuses") or [{}])[0]

def endpoints():
    slices = get("endpointslices", "-l", "kubernetes.io/service-name=health")
    return {e["targetRef"]["name"] for s in slices["items"] for e in (s.get("endpoints") or [])
            if e["conditions"].get("ready")}

def wait(label, start, test):
    while time.monotonic()-start < 180:
        if test():
            print(label, round(time.monotonic()-start, 2), "seconds", flush=True)
            return
        time.sleep(.5)
    raise TimeoutError(label)

def healthy():
    group = pods()
    return len(group)==2 and all(status(p).get("ready") for p in group) and endpoints()==set(map(name,group))

def traffic():
    return k("exec","client","--","wget","-T","2","-qO-","http://health/").strip()

def snapshot():
    k("get","deployments,pods,services","-o","wide","--show-labels")
    k("get","endpointslices","-o","yaml")

if pods() or pods("isolated"):
    raise SystemExit("Use a fresh lab. See README cleanup.")
k("apply","-f","lab/client.yaml")
k("wait","--for=condition=Ready","pod/client","--timeout=120s")
start=time.monotonic()
k("apply","-f","k8s/")
# Observe startup independently of the rollout timer.
from concurrent.futures import ThreadPoolExecutor
def startup():
    last = {}
    while time.monotonic()-start < 180:
        group = pods()
        for pod in group:
            c = status(pod)
            row = (c.get("started"), c.get("ready"), c.get("restartCount"))
            if last.get(name(pod)) != row:
                print("startup",round(time.monotonic()-start,2), name(pod),
                      "started, ready, restarts", row, flush=True)
                last[name(pod)] = row
        if len(group)==2 and all(status(p).get("ready") for p in group):
            return
        time.sleep(.25)

pool = ThreadPoolExecutor(max_workers=1)
observation = pool.submit(startup)
k("rollout","status","deployment/health","--timeout=180s")
print("apply through rollout",round(time.monotonic()-start,2),"seconds")
wait("including endpoints",start,healthy)
observation.result()
pool.shutdown()
k("get","all")
snapshot()
traffic()
a,b=map(name,pods())
k("describe","pod",a)
k("logs",a)
before=status(get("pod",a))["restartCount"]
def drain(on):
    k("exec",a,"--",*(["touch"] if on else ["rm","-f"]),"/tmp/health15-drain")

def state(ready):
    p=get("pod",a)
    return (p["status"]["phase"]=="Running" and status(p)["ready"]==ready
            and (a in endpoints())==ready and status(p)["restartCount"]==before)

try:
    start=time.monotonic()
    drain(True)
    wait("readiness loss",start,lambda:state(False))
    snapshot()
    for _ in range(8):
        if traffic()!="Hello from "+b:
            raise RuntimeError("Unexpected backend")
finally:
    start=time.monotonic()
    drain(False)
wait("readiness recovery",start,lambda:state(True))
snapshot()
k("describe","pod",a)
for _ in range(12):
    if traffic()=="Hello from "+a:
        break

try:
    k("apply","-f","lab/failure.yaml")
    wait("isolated startup",time.monotonic(),lambda:any(status(p).get("started") for p in pods("isolated")))
    victim=name(pods("isolated")[0])
    k("get","pod",victim)
    def failed():
        events=get("events","--field-selector","involvedObject.name="+victim)
        return any("Liveness probe failed" in e["message"] for e in events["items"])
    wait("until first observed failure",time.monotonic(),failed)
    wait("first observed failure to restart",time.monotonic(),
         lambda:status(get("pod",victim)).get("restartCount",0)>0)
    k("describe","pod",victim)
    k("logs",victim,"--previous")
    k("get","events","--sort-by=.metadata.creationTimestamp")
finally:
    k("delete","-f","lab/failure.yaml","--ignore-not-found")
# Recreate the isolated workload with the same path as the working deployment.
try:
    k("apply","-f","lab/recovered.yaml")
    k("rollout","status","deployment/isolated","--timeout=180s")
    k("get","pods")
    time.sleep(20)
    k("get","pods")
    if not all(status(p).get("ready") and status(p)["restartCount"]==0 for p in pods("isolated")):
        raise RuntimeError("Isolated recovery failed")
finally:
    k("delete","-f","lab/recovered.yaml","--ignore-not-found")

start=time.monotonic()
k("delete","pod",a,"--wait=false")
errors=0
def replaced():
    global errors
    try:
        traffic()
    except subprocess.CalledProcessError:
        errors+=1
    return a not in set(map(name,pods())) and healthy()
wait("delete through replacement and endpoints",start,replaced)
print("failed service samples",errors)
k("apply","-f","k8s/")
k("rollout","status","deployment/health")
snapshot()
def counts():
    return {name(p):status(p)["restartCount"] for p in pods()}
first=counts()
time.sleep(20)
snapshot()
traffic()
if first!=counts() or not healthy() or errors:
    raise RuntimeError("Review recovery or failed samples")
print("Two ready backends, unchanged restarts over 20 seconds")


