"""Actual English/Hinglish model-to-tool demo; fresh processes on three dates."""
import subprocess
import sys
import tempfile
from pathlib import Path
from servicemate import ROOT

def main():
    out=ROOT/'evidence'; lines=['Genuine natural-language demo; local Ollama; all customer facts synthetic.',
        'Every CLI command starts a fresh Python process. Replies recorded unchanged.']
    turns=[('2027-01-05','S1','Book R1 on 2027-01-06 at 10:00.'),
           ('2027-01-05','S1','haan confirm karo'),
           ('2027-01-05','S1','Remember my preference is quiet.'),('2027-01-05','S1','yes'),
           ('2027-01-06','S2','What do you remember about me?'),
           ('2027-01-06','S2','Remember my preference is morning.'),('2027-01-06','S2','yes'),
           ('2027-01-07','S3','Mere baare mein kya yaad hai?'),
           ('2027-01-07','S3','Forget my preference.'),('2027-01-07','S3','yes'),
           ('2027-01-07','S3','What do you remember about me?')]
    with tempfile.TemporaryDirectory() as tmp:
        for day,session,message in turns:
            result=subprocess.run([sys.executable,str(ROOT/'servicemate.py'),'--db',str(Path(tmp)/'natural.sqlite3'),
                '--log',str(out/'natural_calls.jsonl'),'--date',day,'--session',session,'--once',message],
                check=True,text=True,capture_output=True)
            lines+=['\nDATE '+day+' | '+session+' | INPUT '+message,result.stdout.strip()]
            print(lines[-2]+'\n'+lines[-1],flush=True)
    (out/'natural_console.txt').write_text('\n'.join(lines)+'\n')

if __name__=='__main__': main()
