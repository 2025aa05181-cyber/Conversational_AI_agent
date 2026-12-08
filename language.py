"""V02: conservative, code-level mixed-language confirmation handling.

Only exact complete confirmation phrases are routed without an LLM. Compound
messages such as 'haan but change the time' never approve an existing action.
Unrecognised natural-language requests go to the model's structured extractor.
"""
import re

CONFIRM = {'yes','confirm','haan','haan confirm karo','haan kar do'}
DECLINE = {'no','decline','nahi','nahi mat karo','mat karo'}

def confirmation(text):
    value=re.sub(r'\s+',' ',text.strip().casefold()).rstrip('.!')
    if value in CONFIRM: return 'yes'
    if value in DECLINE: return 'no'
    return None

def detect(text):
    words=set(re.findall(r'\w+',text.casefold()))
    return 'hi-en' if words & {'haan','nahi','karo','dikhao','meri','mere','kya','bhool','sunao'} else 'en'
