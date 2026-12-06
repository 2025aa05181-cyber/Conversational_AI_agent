"""Generate genuine console evidence from fresh CLI processes on three dates.

Structured demo is deliberately NOT presented as natural-language LLM evidence.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from servicemate import ROOT, req, Agent, Store, Audit, config

def main():
    out=ROOT/'evidence'; out.mkdir(exist_ok=True)
    lines=['ServiceMate structured integration demonstration (no LLM calls).',
           'All customer facts below are synthetic. Each CLI turn is a new Python process.']
    with tempfile.TemporaryDirectory() as tmp:
        db=str(Path(tmp)/'demo.sqlite3')
        def run(day,session,message):
            text=message if isinstance(message,str) else json.dumps({'requests':message})
            lines.append('\nDATE '+day+' | SESSION '+session+' | INPUT '+text)
            result=subprocess.run([sys.executable,str(ROOT/'servicemate.py'),'--json','--db',db,
                '--log',str(out/'demo_calls.jsonl'),'--date',day,'--session',session,'--once',text],
                check=True,text=True,capture_output=True)
            lines.append(result.stdout.strip())
        run('2027-01-05','S1',[req('book',resource='R1',date='2027-01-06',time='10:00')])
        run('2027-01-05','S1','yes')
        run('2027-01-05','S1',[req('remember',key='preference',value='quiet')])
        run('2027-01-05','S1','yes')
        run('2027-01-06','S2',[req('recall')])
        run('2027-01-06','S2',[req('remember',key='preference',value='morning')])
        run('2027-01-06','S2','yes')
        run('2027-01-07','S3',[req('recall')])
        run('2027-01-07','S3',[req('forget',key='preference')])
        run('2027-01-07','S3','yes')
        run('2027-01-07','S3',[req('recall')])
        store=Store(Path(tmp)/'failure.sqlite3'); audit=Audit(out/'demo_calls.jsonl')
        actor=Agent(store,audit,dict(config(),failure_rate=0.0),failures=[True,False],sleeper=lambda _:None)
        lines.append('\nFAILURE RECOVERY: forced transient failure, then successful status read.')
        lines.extend(actor.turn(structured={'requests':[req('status')]})); store.close()
    (out/'demo_console.txt').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines))

if __name__=='__main__': main()
