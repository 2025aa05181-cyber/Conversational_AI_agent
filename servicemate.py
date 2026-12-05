"""ServiceMate public facade and CLI; implementation split into sm/ components."""
from sm.contracts import *
from sm.audit import Audit
from sm.nlu import Model,validate,project_unused,expand_compact,ground_slots
from sm.memory import context
from sm.storage import Store
from sm.agent import Agent
from sm.cli import main

if __name__=='__main__':
    main()
