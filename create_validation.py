"""Freeze a separate paraphrase set BEFORE testing the compact extractor.

This set is newly authored during development, not an independently collected
benchmark. Do not tune individual rules against its outcomes.
"""
import hashlib
import json
from servicemate import ROOT,req

ROWS=[
 ('Please reserve R2 for 2027-02-11 at 14:00.','en','complete',[req('book',resource='R2',date='2027-02-11',time='14:00')]),
 ('R1 free hai 2027-02-12 ko 12:30 pe?','hi-en','complete',[req('availability',resource='R1',date='2027-02-12',time='12:30')]),
 ('Could you list the reservations I already have?','en','complete',[req('status')]),
 ('Maine jo rooms reserve kiye hain woh dikha do.','hi-en','complete',[req('status')]),
 ('I want to withdraw booking B77.','en','complete',[req('cancel',record='B77')]),
 ('B88 wali reservation hata do please.','hi-en','complete',[req('cancel',record='B88')]),
 ('Please keep this preference: afternoon.','en','memory',[req('remember',key='preference',value='afternoon',scope='private')]),
 ('Meri preference silent hai, isko yaad rakhna.','hi-en','memory',[req('remember',key='preference',value='silent',scope='private')]),
 ('Delete the preference you saved for me.','en','memory',[req('forget',key='preference')]),
 ('Meri saved preference delete kar dena.','hi-en','memory',[req('forget',key='preference')]),
 ('Which personal facts have you stored for me?','en','memory',[req('recall')]),
 ('Meri kaunsi details saved hain?','hi-en','memory',[req('recall')]),
 ('How much would cancelling a reservation cost?','en','complete',[req('rule')]),
 ('Reservation cancel karne ka charge kitna hai?','hi-en','complete',[req('rule')]),
 ('The equipment in R2 needs fixing; open a maintenance ticket.','en','complete',[req('ticket',resource='R2')]),
 ('R1 ka AC kharab hai, maintenance complaint bana do.','hi-en','complete',[req('ticket',resource='R1')]),
 ('Reserve R2 at 16:00.','en','missing',[req('book',resource='R2',time='16:00')]),
 ('Please arrange a room on 2027-02-15.','en','missing',[req('book',date='2027-02-15')]),
 ('Remove a reservation for me.','en','missing',[req('cancel')]),
 ('List my existing reservations, then tell me what you have stored about me.','en','multiple',[req('status'),req('recall')]),
 ('Check R2 on 2027-02-16 at 09:30 and raise a maintenance ticket for R1.','en','multiple',[req('availability',resource='R2',date='2027-02-16',time='09:30'),req('ticket',resource='R1')]),
 ('Find R1 availability on 2027-02-17 at 13:00 and the cancellation charge.','en','multiple',[req('availability',resource='R1',date='2027-02-17',time='13:00'),req('rule')]),
 ('Who won a football game yesterday?','en','scope',[req('scope')]),
 ('Please compose a bedtime story.','en','scope',[req('scope')])]

if __name__=='__main__':
    path=ROOT/'data/validation_cases.json'
    if path.exists(): raise SystemExit('Already frozen; do not overwrite validation cases.')
    rows=[{'id':'U%02d'%i,'pair':None,'language':lang,'category':cat,'text':text,'expected':{'requests':expected}}
          for i,(text,lang,cat,expected) in enumerate(ROWS,1)]
    path.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')
    (ROOT/'data/validation.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest()+'  validation_cases.json\n')
    print('Frozen 24 new paraphrases (8 Hinglish). Do not tune on their results.')
