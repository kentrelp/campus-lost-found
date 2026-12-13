"""AI-assisted safety tests: execute the real release script with fake cloud commands."""
import json
import os
from pathlib import Path
import subprocess

import pytest


@pytest.mark.parametrize('failure', ['', 'candidate', 'production', 'promotion'])
def test_release_and_rollback(tmp_path, failure):
    state = {'status': {'url': 'https://production.example', 'traffic': [
        {'revisionName': 'previous', 'percent': 100},
        {'revisionName': 'candidate', 'tag': 'ci-test-1', 'url': 'https://candidate.example'},
    ]}}
    cloud = tmp_path / 'gcloud'
    cloud.write_text('''#!/usr/bin/env python3
import os,sys,json
from pathlib import Path
a=sys.argv[1:]
with open(os.environ['COMMAND_LOG'],'a') as f: f.write(' '.join(a)+'\\n')
if 'describe' in a:
    print('https://production.example' if '--format=value(status.url)' in a else os.environ['FAKE_STATE'])
if os.environ['FAILURE']=='promotion' and '--to-revisions' in a and 'candidate=100' in a:
    sys.exit(1)
''')
    curl = tmp_path / 'curl'
    curl.write_text('''#!/usr/bin/env python3
import os,sys
url=sys.argv[-1]
if os.environ['FAILURE'] in ('candidate','production') and os.environ['FAILURE']+'.example' in url:
    print('{"status":"broken"}')
else: print('{"status":"ok"}')
''')
    cloud.chmod(0o755)
    curl.chmod(0o755)
    log = tmp_path / 'commands'
    env = {**os.environ, 'PATH': str(tmp_path)+os.pathsep+os.environ['PATH'],
           'GITHUB_STEP_SUMMARY': str(tmp_path / 'test-summary.md'),
           'COMMAND_LOG': str(log), 'FAKE_STATE': json.dumps(state), 'FAILURE': failure,
           'GCP_PROJECT': 'test', 'GCP_REGION': 'test', 'CLOUD_RUN_SERVICE': 'test',
           'IMAGE': 'test:image', 'GITHUB_RUN_ID': 'test', 'GITHUB_RUN_ATTEMPT': '1'}
    result = subprocess.run(['bash', 'scripts/deploy.sh'], env=env, capture_output=True, text=True)
    commands = log.read_text()
    assert (result.returncode == 0) == (failure == ''), result.stderr
    assert '--no-traffic' in commands
    assert '--remove-tags ci-test-1' in commands
    if failure == 'candidate':
        assert '--to-revisions candidate=100' not in commands
    if failure in ('production', 'promotion'):
        assert '--to-revisions previous=100' in commands
    if not failure:
        assert '--to-revisions candidate=100' in commands
        assert '--to-revisions previous=100' not in commands
