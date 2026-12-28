import os
import subprocess,time,urllib.request as u,urllib.error,pathlib,tempfile
# Run the JDK binary directly so terminating it also releases the JAR on Windows.
java = str(pathlib.Path(os.environ["JAVA_HOME"]) / "bin" / "java") if os.getenv("JAVA_HOME") else "java"
with tempfile.TemporaryDirectory(dir='.') as tmp, open('evidence/server.txt','w') as log:
 start=time.monotonic()
 p=subprocess.Popen([java,'-Djava.io.tmpdir='+str(pathlib.Path(tmp).resolve()),'-jar','target/health.jar','--server.address=127.0.0.1','--server.port=18315'],stdout=log,stderr=log)
 def check(path,code):
  try:r=u.urlopen('http://127.0.0.1:18315/'+path,timeout=2)
  except u.HTTPError as e:r=e
  print(round(time.monotonic()-start,3),'s GET /'+path,r.status,r.read().decode()[:120])
  assert r.status==code
 try:
  for i in range(150):
   assert p.poll() is None
   try:check('health/ready',200);break
   except u.URLError:time.sleep(.2)
  else:raise TimeoutError
  check('',200)
  f=pathlib.Path(tmp)/'health15-drain'
  f.touch()
  print('marker created')
  check('health/ready',503)
  check('health/live',200)
  f.unlink()
  print('marker removed')
  check('health/ready',200)
  check('missing',404)
 finally:p.terminate();p.wait()

