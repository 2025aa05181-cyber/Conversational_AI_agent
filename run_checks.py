"""Run meaningful tests and append individual outcomes to a separate log."""
import json
import platform
import sys
import unittest
from pathlib import Path
from servicemate import Audit

if __name__ == '__main__':
    log=Audit('evidence/checks.jsonl')
    class Result(unittest.TextTestResult):
        def addSuccess(self,test):
            super().addSuccess(test); log.log('test_result',case=test.id(),passed=True)
        def addFailure(self,test,err):
            super().addFailure(test,err); log.log('test_result',case=test.id(),passed=False,error='assertion')
        def addError(self,test,err):
            super().addError(test,err); log.log('test_result',case=test.id(),passed=False,error=err[0].__name__)
    log.log('environment',python=platform.python_version(),kind='structured behavioral tests; includes explicitly mocked model validation tests')
    suite=unittest.defaultTestLoader.discover('.',pattern='test_system.py')
    result=unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite)
    summary={'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
             'successful':result.wasSuccessful(),'run':log.run,'kind':'behavioral tests, NOT LLM accuracy'}
    Path('evidence').mkdir(exist_ok=True)
    Path('evidence/checks_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2)); sys.exit(0 if result.wasSuccessful() else 1)
