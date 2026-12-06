"""Readiness audit; never marks missing external evidence as verified."""
import json
import subprocess
from pathlib import Path
from servicemate import ROOT, config

def check():
    team=json.loads((ROOT/'team.json').read_text()); cfg=config(); pending=[]
    def need(condition,message):
        if not condition: pending.append(message)
    need(cfg['group']==109 and cfg['variant']=='V02' and cfg['challenge']==2,'Confirm Group 109 / V02 allocation.')
    need(bool(team['uploader_bits_id']),'Confirm the ZIP uploader BITS ID.')
    need(bool(team['repository_url']),'Provide the project GitHub repository URL (profile link is insufficient).')
    need(team['faculty_repository_access'],'Verify faculty repository access.')
    need(bool(team['stream_video_url']),'Record a 12-20 minute Microsoft Stream demo; provide the URL.')
    need(team['faculty_video_access'],'Verify faculty video access.')
    need(team['prayogshala_verified'],'Run development/tests on BITS Prayogshala and add genuine screenshots.')
    need(bool(team['variant_calculation_clarification']),'Clarify the requested four-ID variant calculation: no formula is in the attachment.')
    need(bool(team['deadline_extension']),'Confirm submission acceptance/extension after the attachment deadline (28 November 2026).')
    for member in team['members']:
        for key in ('owned_component','test_activity','reviewed_work','commits','video_timestamps'):
            need(bool(member[key]),member['bits_id']+': add actual '+key+' evidence.')
    for filename in ('evidence/checks_summary.json','evidence/demo_console.txt','evidence/monthly_estimate.json',
                     'evidence/memory_summary.json','evidence/routing_summary.json','evidence/reply_quality_summary.json'):
        need((ROOT/filename).exists(),'Complete '+filename)
    summary=ROOT/'evidence/checks_summary.json'
    if summary.exists(): need(json.loads(summary.read_text())['successful'],'Resolve failing automated checks.')
    need((ROOT/'reports/report.pdf').exists(),'Review and finalise the draft report as reports/report.pdf (main report <=10 pages).')
    need((ROOT/'evidence/prayogshala').exists() and any((ROOT/'evidence/prayogshala').glob('*')),
         'Add actual Prayogshala verification screenshots, without credentials.')
    # Do not accidentally use a parent/other repository.
    if not (ROOT/'.git').exists():
        pending.append('Create/use a separate Git repository here, retain authentic member commits and tag assignment-1.')
    else:
        found=subprocess.run(['git','-C',str(ROOT),'rev-parse','--verify','refs/tags/assignment-1'],capture_output=True,text=True)
        need(found.returncode==0,'Create assignment-1 tag after the final review.')
    return {'ready_for_submission':not pending,'pending':pending,
            'expected_zip_name':(team['uploader_bits_id'] or '<UPLOADER_BITS_ID>')+'_V02_MP1.zip',
            'note':'Local checks cannot verify faculty access, actual video duration, contribution authenticity or successful LMS upload.'}

if __name__=='__main__':
    result=check(); (ROOT/'submission_review.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ready_for_submission'] else 2)
