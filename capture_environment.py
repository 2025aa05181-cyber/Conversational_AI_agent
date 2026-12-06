"""Record actual runtime versions without collecting user identity or secrets."""
import json
import platform
import sqlite3
import urllib.request
from servicemate import ROOT,config,source_digest

if __name__=='__main__':
    cfg=config()
    with urllib.request.urlopen(cfg['ollama_url']+'/api/version',timeout=10) as result:
        version=json.load(result)
    data={'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,
          'os':platform.system(),'os_version':platform.mac_ver()[0],
          'machine':platform.machine(),'ollama':version,'batch_size':1,
          'inference_transport':'local HTTP; urllib standard library',
          'application_source_sha256':source_digest(),'dependencies':'Python stdlib; no pip packages',
          'execution_location':'local machine; not BITS Prayogshala'}
    (ROOT/'evidence/runtime_environment.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(data,indent=2))
