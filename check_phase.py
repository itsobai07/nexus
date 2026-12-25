"""Run the cumulative NYX checks. Safe to run while a Windows panel is open."""
import argparse
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent

def check(title,command,**env):
    print('\n'+title,flush=True)
    try:
        result=subprocess.run(command,cwd=ROOT,env={**os.environ,**env},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding='utf-8',errors='replace',timeout=240)
    except (OSError,subprocess.TimeoutExpired) as exc:
        print('Could not complete:',exc)
        return False
    text=result.stdout
    if result.returncode:
        print(text)
        return False
    python=re.search(r'Ran (\d+) tests? in ([\d.]+)s',text)
    if python:
        if 'skipped=' in text:
            print(text)
            return False
        print('Passed',python[1],'tests in',python[2],'seconds')
        return int(python[1])>0
    if '--test' in command:
        node=re.search(r'(?:#|ℹ)\s+pass\s+(\d+)',text)
        if not node or re.search(r'(?:skipped|cancelled|todo)\s+[1-9]',text):
            print(text)
            return False
        print('Passed',node[1],'tests')
        return int(node[1])>0
    print(text.strip())
    return True

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--commands',action='store_true',help='Only run the command matrix and queue stress checks')
    args=parser.parse_args()
    py=[sys.executable,'-E','-s','-B']
    discover=py+['-m','unittest','discover','-s','tests']
    if args.commands:
        commands=check('Command matrix and task interruptions',discover+['-p','test_command_matrix.py'])
        interactions=check('Window interaction and monitoring stress tests',discover+['-p','test_interaction.py'])
        return 0 if commands and interactions else 1
    print('NEXUS / NYX   |   Offline phase verification')
    print('Includes command routing, interruptions, approvals, and isolated file tests.')
    # Tests must never write to the user's notes, settings or error log.
    with tempfile.TemporaryDirectory(prefix='nyx-check-') as data:
        results=[check('Python regression tests and command matrix',discover,LOCALAPPDATA=data)]
    node=shutil.which('node.exe' if os.name=='nt' else 'node')
    if node:
        results.append(check('Interface tests',[node,'--test',*map(str,sorted((ROOT/'tests').glob('*.test.cjs')))]))
    else:
        results.append(False)
        print('Node is missing. Interface tests did not run.')
    results.append(check('Read-only host checks',py+['-c',
        "import os; os.environ['NYX_NO_LOG']='1'; "
        "import server,voice,actions; s=server.Session(); r=s.dispatch('status',{}); "
        "print('Whisper runtime:',bool(voice.engine()),'Chrome:',bool(actions.CHROME),'Kali VM:',bool(actions.VM),'Cloud calls:',r['cloud']); "
        "print('Memory command:',s.dispatch('command',{'value':'Memory usage'})['message'][:29])"]))
    print('\nOffline checks passed.' if all(results) else '\nVerification incomplete. Review the failures above.')
    print('Live microphone, cloud providers, and real app launches require separate validation.')
    print('The optional administrator transport has a separate local check in admin/Check-Channel.ps1. This suite checks its access policy only.')
    return 0 if all(results) else 1

if __name__=='__main__':
    raise SystemExit(main())
