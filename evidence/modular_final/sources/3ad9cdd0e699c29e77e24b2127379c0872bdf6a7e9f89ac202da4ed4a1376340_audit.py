"""Metadata-only operational audit log. Proposed owner: Sujoy."""
import argparse
import datetime as dt
import hashlib
import json
import random
import re
import sqlite3
import time
import urllib.request
import uuid
from pathlib import Path
from .contracts import *

class Audit:

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run = uuid.uuid4().hex

    def log(self, event, **data):
        with self.path.open('a') as f:
            f.write(json.dumps({'utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'run': self.run, 'event': event, **data}, sort_keys=True) + '\n')
