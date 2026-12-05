"""Only use explicit rows from the supplied brief; do not invent ID formulae."""
import argparse
import json
from servicemate import ROOT

GROUPS=list(range(108,137))+list(range(138,143))
DOMAINS=['office','appliance','society','library','car','grooming','electricity']

def allocation(group):
    if group not in GROUPS:
        raise ValueError('Group absent from supplied table. Ask faculty for allocation.')
    index=GROUPS.index(group)
    return {'group':group,'variant':'V%02d'%(index+1),'domain':DOMAINS[index//5],
            'challenge':index%5+1}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--group',type=int,required=True); args=p.parse_args()
    path=ROOT/'config.json'; cfg=json.loads(path.read_text()); cfg.update(allocation(args.group))
    cfg['context_tokens']=3000 if cfg['challenge']==1 else 8192
    cfg['failure_rate']=0.2 if cfg['challenge']==4 else 0.0
    cfg['note']='Allocation from group table. Domain-specific rules/data still need review before final runs.'
    path.write_text(json.dumps(cfg,indent=2)+'\n'); print(json.dumps(cfg,indent=2))
