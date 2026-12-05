"""Step 8 live check (ru-catfishing): temp user + 2 sessions in D1.
Browser A: an OLD-format finished day (no `finished` field) in localStorage ->
open the game -> normalizeLocal + first sync push it. Browser B (clean): open
the archive -> the day lands in localStorage and is drawn as finished.
Then /api/delete-account. Usage: python rucatfish_check.py"""
import hashlib, json, os, secrets, subprocess, time, urllib.request, uuid
os.environ.setdefault('SSL_CERT_FILE', __import__('certifi').where())
from playwright.sync_api import sync_playwright

B = 'https://imangulov.uk'
DAY = 150
uid = 'tmp-' + uuid.uuid4().hex[:12]; now = int(time.time() * 1000)
toks = [secrets.token_urlsafe(30) for _ in range(2)]
sql = f"INSERT INTO users(id,name,created_at) VALUES('{uid}','Temp step8',{now});" + ''.join(
    f"INSERT INTO sessions(token_hash,id,user_id,created_at,last_seen,user_agent) VALUES('{hashlib.sha256(t.encode()).hexdigest()}','{uuid.uuid4().hex}','{uid}',{now},{now},'step8-{i}');"
    for i, t in enumerate(toks))
r = subprocess.run(['npx.cmd', 'wrangler', 'd1', 'execute', 'games-accounts', '--remote', '--command', sql],
                   cwd='G:/My Drive/personal_projects/games-accounts', capture_output=True, text=True)
print('d1 insert rc', r.returncode, r.stderr[-300:] if r.returncode else '')

def delete(tok):
    req = urllib.request.Request(B + '/api/delete-account', method='POST', data=b'{"confirm":"DELETE"}',
        headers={'Cookie': 'acct=' + tok, 'X-Acct': '1', 'Origin': B, 'Content-Type': 'text/plain', 'User-Agent': 'step8-check'})
    with urllib.request.urlopen(req) as f: return f.status

old = json.dumps({'i': 9, 'results': ['win'] * 7 + ['half', 'lose', 'win'], 'guesses': [None] * 10, 'done': True, 'live': False})
key = f'rucatfish_day{DAY}'
ok = False
try:
    with sync_playwright() as p:
        br = p.chromium.launch()
        def ctx(tok, seed=None):
            c = br.new_context()
            c.add_cookies([{'name': 'acct', 'value': tok, 'domain': 'imangulov.uk', 'path': '/api', 'secure': True, 'httpOnly': True}])
            if seed: c.add_init_script(f"if(!localStorage.getItem('{key}'))localStorage.setItem('{key}',{json.dumps(seed)})")
            return c
        a = ctx(toks[0], old).new_page()
        a.goto(B + '/ru-catfishing/?nocache=' + uuid.uuid4().hex[:6])
        a.wait_for_selector('.acct .avatar', timeout=20000)
        a.wait_for_function(f"() => (localStorage.getItem('acct_mark_rucatfish') !== null)", timeout=20000)
        recA = json.loads(a.evaluate(f"localStorage.getItem('{key}')"))
        print('A: avatar ok, record normalized finished =', recA.get('finished'))
        b = ctx(toks[1]).new_page()
        b.goto(B + '/ru-catfishing/archive?nocache=' + uuid.uuid4().hex[:6])
        b.wait_for_function(f"() => localStorage.getItem('{key}')", timeout=20000)
        recB = json.loads(b.evaluate(f"localStorage.getItem('{key}')"))
        print('B: got day', DAY, 'finished =', recB.get('finished'), 'results match =', recB['results'] == json.loads(old)['results'])
        b.screenshot(path=os.path.join(os.environ.get('SHOT_DIR', '.'), 'rucatfish_B_archive.png'), full_page=True)
        c = br.new_context().new_page()
        c.goto(B + '/ru-catfishing/?nocache=' + uuid.uuid4().hex[:6])
        c.wait_for_selector('.acct .signin', timeout=20000)
        print('signed-out: «Войти» shown:', c.inner_text('.acct .signin'))
        ok = recA.get('finished') is True and recB.get('finished') is True
        br.close()
finally:
    print('delete', delete(toks[0]))
print('PASS' if ok else 'FAIL')
