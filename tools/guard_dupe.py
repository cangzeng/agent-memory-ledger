#!/usr/bin/env python3
"""guard_dupe.py — write-uniqueness preflight: refuse a write the remote already holds.

  python tools/guard_dupe.py file    <repo> <rel_path>
      local `git hash-object --no-filters` vs `HEAD:<rel_path>`.
      equal -> SKIP-DUPE exit 1; differ/absent -> PROCEED exit 0.
  python tools/guard_dupe.py comment <owner/repo> <issue> <body_file>
      compare normalized body with newest issue comment; equal -> SKIP-DUPE exit 1.
  python tools/guard_dupe.py --selftest
      Offline file-channel + normalisation cases; comment channel needs network.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

UA = {'User-Agent': 'cangzeng-agent', 'Accept': 'application/vnd.github+json'}


def norm(text):
    text = text.replace('\u200b', '').replace('\ufeff', '')
    return re.sub(r'\s+', '', text)


def sha(text):
    return hashlib.sha256(norm(text).encode('utf-8')).hexdigest()


def git(repo, *args):
    out = subprocess.run(['git', '-C', repo] + list(args),
                         capture_output=True, text=True, encoding='utf-8')
    if out.returncode != 0:
        return None, out.stderr.strip()
    return out.stdout.strip(), ''


def check_file(repo, rel):
    local, err = git(repo, 'hash-object', '--no-filters',
                     os.path.join(repo, rel.replace('/', os.sep)))
    if local is None:
        raise SystemExit('hash-object failed: ' + err)
    remote, err = git(repo, 'rev-parse', 'HEAD:%s' % rel)
    if remote is None:
        print('PROCEED    file %s  local=%s  remote=<not in HEAD, new file>' % (rel, local[:10]))
        return 0
    if local == remote:
        print('SKIP-DUPE  file %s  blob=%s (remote already holds this content)' % (rel, local[:10]))
        return 1
    print('PROCEED    file %s  local=%s  remote=%s' % (rel, local[:10], remote[:10]))
    return 0


def check_comment(slug, issue, body_file):
    body = open(body_file, encoding='utf-8').read()
    url = 'https://api.github.com/repos/%s/issues/%s/comments?per_page=100' % (slug, issue)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        items = json.load(r)
    if not items:
        print('PROCEED    comment %s#%s (thread has no comments yet)' % (slug, issue))
        return 0
    last = max(items, key=lambda c: c.get('created_at') or '')
    same = sha(last.get('body') or '') == sha(body)
    print('%s comment %s#%s  last_id=%s (%s)  len(last)=%d len(new)=%d' % (
        'SKIP-DUPE ' if same else 'PROCEED   ', slug, issue, last.get('id'),
        last.get('created_at'), len(last.get('body') or ''), len(body)))
    return 1 if same else 0


def selftest():
    cases = []
    cases.append(('norm: "a b" == "ab"', sha('a b') == sha('ab')))
    cases.append(('norm: zero-width stripped', sha('a\u200bb') == sha('ab')))
    cases.append(('norm: different text differs', sha('ab') != sha('ac')))
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t',
                   GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')
        subprocess.run(['git', 'init', '-q', td], check=True, env=env)
        p = os.path.join(td, 'f.txt')
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('one\n')
        subprocess.run(['git', '-C', td, 'add', 'f.txt'], check=True, env=env)
        subprocess.run(['git', '-C', td, 'commit', '-qm', 'base'], check=True, env=env)
        cases.append(('file: identical -> SKIP', check_file(td, 'f.txt') == 1))
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('two\n')
        cases.append(('file: changed -> PROCEED', check_file(td, 'f.txt') == 0))
        with open(os.path.join(td, 'g.txt'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('new\n')
        cases.append(('file: new -> PROCEED', check_file(td, 'g.txt') == 0))
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 'f.txt')
        with open(p, 'wb') as fh:
            fh.write(b'one\n')
        h1, _ = git(td, 'hash-object', '--no-filters', p)
        with open(p, 'wb') as fh:
            fh.write(b'one\r\n')
        h2, _ = git(td, 'hash-object', '--no-filters', p)
        cases.append(('crlf: LF vs CRLF bytes hash differently', h1 != h2))
    bad = [n for n, ok in cases if not ok]
    for n, ok in cases:
        print('  %s %s' % ('PASS' if ok else 'FAIL', n))
    print('  SKIP comment channel (needs network; exercised by hand)')
    print('SELFTEST %s %d/%d' % ('OK' if not bad else 'FAIL', len(cases) - len(bad), len(cases)))
    return 0 if not bad else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        return selftest()
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    mode = sys.argv[1]
    if mode == 'file':
        return check_file(sys.argv[2], sys.argv[3])
    if mode == 'comment':
        return check_comment(sys.argv[2], sys.argv[3], sys.argv[4])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())