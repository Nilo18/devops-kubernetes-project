from pathlib import Path
import yaml,ast
for f in ['experiments.py','smoke.py']:
    ast.parse(Path(f).read_text())
files={p.stem:yaml.safe_load(p.read_text()) for p in Path('.').rglob('*.yaml')}
assert files['namespace']['metadata']['name']=='probe15'
for key in ('deployment','failure','recovered','startup'):
    spec=files[key]['spec']
    labels=spec['template']['metadata']['labels']
    assert labels==spec['selector']['matchLabels']
    assert (labels==files['service']['spec']['selector'])==(key=='deployment')
    c=spec['template']['spec']['containers'][0]
    assert c['ports'][0]['name']==files['service']['spec']['ports'][0]['targetPort']
    for probe in ('startupProbe','readinessProbe','livenessProbe'):
        assert c[probe]['httpGet']['port']=='http'
    assert (c['livenessProbe']['httpGet']['path']=='/missing')==(key=='failure')
    print(key,labels,spec['replicas'],c['ports'],c['livenessProbe']['httpGet'])
print('YAML parse, selectors, named ports, failure isolation and Python syntax passed')
