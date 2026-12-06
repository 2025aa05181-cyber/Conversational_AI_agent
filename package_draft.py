"""Build a review archive; explicitly not the final LMS submission ZIP."""
import hashlib
import json
import zipfile
from servicemate import ROOT

if __name__=='__main__':
    dist=ROOT/'dist'; dist.mkdir(exist_ok=True)
    files=[p for p in sorted(ROOT.rglob('*')) if p.is_file()
           and not any(x in ('dist','runtime','__pycache__','.git','.venv') for x in p.relative_to(ROOT).parts)
           and p.name!='.env' and '.sqlite3' not in p.name and p.suffix!='.pyc']
    manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    archive=dist/'ServiceMate_V02_WORKING_DRAFT.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for path in files: z.write(path,'ServiceMate/'+str(path.relative_to(ROOT)))
        z.writestr('ServiceMate/archive_manifest.json',json.dumps(manifest,indent=2)+'\n')
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None: raise SystemExit('ZIP integrity check failed')
    print(json.dumps({'archive':str(archive),'file_count':len(files),'status':'WORKING DRAFT; not a final tagged LMS submission'},indent=2))
