"""Write only look-up metadata, never feed descriptions, credentials or job content."""
from pathlib import Path
import subprocess as sp
import re,json,hashlib,datetime as dt

def git(*args,data=None):
    return sp.check_output(['git',*args],input=data).strip()

def payload():
    runtime=json.loads(Path('_remote/runtime.json').read_text('utf8'))
    assert runtime['base']==hashlib.sha256(Path('_data/remote.json').read_bytes()).hexdigest()
    sig=re.search('data-offers="([0-9a-f]{20})"',Path('hr/poslovi/remote/index.html').read_text('utf8'))[1]
    dates=[dt.datetime.fromisoformat(runtime['sources'][name]['checked']).isoformat()
           for name in ('We Work Remotely','Remotive')]
    return (json.dumps(dict(offers=sig,checked=dates))+'\n').encode()

def publish():
    ref='refs/heads/codex/remote-status'
    body=payload()
    old=git('ls-remote','origin',ref)
    parents=[]
    if old:
        git('fetch','--depth=1','origin',ref)
        sha=old.split()[0].decode()
        if git('show',sha+':status.json')==body.strip():
            return
        parents=['-p',sha]
    blob=git('hash-object','-w','--stdin',data=body)
    tree=git('mktree',data=b'100644 blob '+blob+b'\tstatus.json\n')
    commit=git('-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com',
               'commit-tree',tree.decode(),*parents,'-m','JOBLY-COLLECTOR-01 Verified source times')
    assert git('ls-remote','origin','refs/heads/main').split()[0]==git('rev-parse','HEAD')
    git('push','origin',commit.decode()+':'+ref)
    assert git('ls-remote','origin',ref).split()[0]==commit
    print('Verified remote status',commit.decode())

if __name__=='__main__':
    publish()
