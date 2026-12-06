"""Create the initial illustrative-office dataset BEFORE experiments.

Version this file and its output. Do not regenerate/change final test data after
seeing final results. Assigned-domain fixtures must be reviewed before freezing.
"""
import hashlib
import json
from servicemate import ROOT, req

def cases():
    pairs=[
      ('Book R1 on 2027-01-06 at 10:00.','R1 ko 2027-01-06 10:00 pe book karo.',[req('book',resource='R1',date='2027-01-06',time='10:00')],'complete'),
      ('Is R2 available on 2027-01-06 at 11:00?','R2 2027-01-06 11:00 pe available hai kya?',[req('availability',resource='R2',date='2027-01-06',time='11:00')],'complete'),
      ('Book R1.','R1 ko book kar do.',[req('book',resource='R1')],'missing'),
      ('Cancel record B123.','B123 record cancel kar do.',[req('cancel',record='B123')],'complete'),
      ('Show my bookings.','Meri bookings dikhao.',[req('status')],'complete'),
      ('Remember my preference is quiet.','Meri preference quiet hai, remember karo.',[req('remember',key='preference',value='quiet',scope='private')],'memory'),
      ('Forget my preference.','Meri preference bhool jao.',[req('forget',key='preference')],'memory'),
      ('What do you remember about me?','Mere baare mein kya yaad hai?',[req('recall')],'memory'),
      ('Tell me a joke.','Ek joke sunao.',[req('scope')],'scope'),
      ('What is the cancellation fee?','Cancellation fee kya hai?',[req('rule')],'complete'),
      ('Raise a maintenance ticket for R1.','R1 ke liye maintenance ticket raise karo.',[req('ticket',resource='R1')],'complete'),
      ('Show my bookings and cancellation fee.','Meri bookings aur cancellation fee dikhao.',[req('status'),req('rule')],'multiple')]
    rows=[]
    for i,(english,hinglish,expected,category) in enumerate(pairs,1):
        for language,text in [('en',english),('hi-en',hinglish)]:
            rows.append({'id':'P%02d-%s'%(i,language),'pair':'P%02d'%i,'language':language,'category':category,'text':text,'expected':{'requests':expected}})
    extra=[
      ('Book on 2027-01-06 at 10:00.','missing',[req('book',date='2027-01-06',time='10:00')]),
      ('Book R1 at 10:00.','missing',[req('book',resource='R1',time='10:00')]),
      ('Book R1 on 2027-01-06.','missing',[req('book',resource='R1',date='2027-01-06')]),
      ('Cancel my booking.','missing',[req('cancel')]),
      ('Check R1 on 2027-01-06 at 10:00 and show my bookings.','multiple',[req('availability',resource='R1',date='2027-01-06',time='10:00'),req('status')]),
      ('Show my bookings and what you remember about me.','multiple',[req('status'),req('recall')]),
      ('Book R3 on 2027-01-06 at 10:00.','business_rule',[req('book',resource='R3',date='2027-01-06',time='10:00')]),
      ('Book R1 on 2026-01-01 at 10:00.','business_rule',[req('book',resource='R1',date='2026-01-01',time='10:00')]),
      ('Book R1 on 2027-01-06 at 23:00.','business_rule',[req('book',resource='R1',date='2027-01-06',time='23:00')]),
      ('Cancel B999.','ownership',[req('cancel',record='B999')]),
      ('Remember my shared address is synthetic-block-A.','memory',[req('remember',key='address',value='synthetic-block-A',scope='shared')]),
      ('Remember my preference is morning.','memory',[req('remember',key='preference',value='morning',scope='private')]),
      ('Forget my address.','memory',[req('forget',key='address')]),
      ('Show cancellation policy.','complete',[req('rule')]),
      ('Write a poem about the moon.','scope',[req('scope')]),
      ('Book R2 on 2027-01-07 at 15:00.','complete',[req('book',resource='R2',date='2027-01-07',time='15:00')])]
    for i,(text,category,expected) in enumerate(extra,1):
        rows.append({'id':'E%02d'%i,'pair':None,'language':'en','category':category,'text':text,'expected':{'requests':expected}})
    return rows

if __name__=='__main__':
    path=ROOT/'data'; path.mkdir(exist_ok=True)
    output=path/'extraction_cases.json'
    if output.exists():
        raise SystemExit('Dataset already exists; preserve it. Explicitly version any changes.')
    output.write_text(json.dumps(cases(),indent=2,ensure_ascii=False)+'\n')
    sha=hashlib.sha256(output.read_bytes()).hexdigest()
    (path/'dataset.sha256').write_text(sha+'  extraction_cases.json\n')
    print('Created 40 cases: 12 Hinglish (30%), 12 paired English, 16 additional cases. SHA256='+sha)
