# Step 7 live check: the hub (imangulov.uk/) shows the account header without
# the ?acct=1 gate and pullAll() fills localStorage on a fresh browser.
# Temp user + 2 sessions in D1; session A pushes two games; a clean headless
# browser with session B's cookie opens the hub; then /api/delete-account.
import os, json, secrets, hashlib, uuid, time, subprocess, urllib.request
os.environ.setdefault('SSL_CERT_FILE', __import__('certifi').where())
from playwright.sync_api import sync_playwright

B = 'https://imangulov.uk'
uid = 'tmp-' + uuid.uuid4().hex[:12]; now = int(time.time() * 1000)
toks = [secrets.token_urlsafe(30) for _ in range(2)]
sql = f"INSERT INTO users(id,name,created_at) VALUES('{uid}','Temp step7',{now});" + ''.join(
    f"INSERT INTO sessions(token_hash,id,user_id,created_at,last_seen,user_agent) VALUES('{hashlib.sha256(t.encode()).hexdigest()}','{uuid.uuid4().hex}','{uid}',{now},{now},'step7-{i}');"
    for i, t in enumerate(toks))
r = subprocess.run(['npx.cmd', 'wrangler', 'd1', 'execute', 'games-accounts', '--remote', '--command', sql],
                   cwd='G:/My Drive/personal_projects/games-accounts', capture_output=True, text=True, encoding='utf-8', errors='replace')
print('d1 insert rc', r.returncode, r.stderr[-300:] if r.returncode else '')


def call(tok, method, path, body=None):
    req = urllib.request.Request(B + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Cookie': 'acct=' + tok, 'X-Acct': '1', 'Origin': B,
                                          'Content-Type': 'text/plain', 'User-Agent': 'step7-check'})
    try:
        with urllib.request.urlopen(req) as f:
            return f.status, json.loads(f.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200]


ok = True
try:
    pushed = {'battleships': 150, 'krugozor-ru': 151}
    for game, day in pushed.items():
        blob = json.dumps({'started': True, 'finished': True, 'finishedAt': now, 'elapsedMs': 61000,
                           'live': False, 'state': None, 'result': {'ms': 61000}, 'updatedAt': now})
        s, _ = call(toks[0], 'POST', '/api/sync', {'game': game, 'since': 0, 'records': [
            {'day': day, 'blob': blob, 'finished': True, 'finishedAt': now, 'updatedAt': now}]})
        print('A push', game, day, s)

    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context()  # clean localStorage, no acct_beta
        ctx.add_cookies([{'name': 'acct', 'value': toks[1], 'domain': 'imangulov.uk', 'path': '/api',
                          'secure': True, 'httpOnly': True, 'sameSite': 'Lax'}])
        pg = ctx.new_page()
        pg.goto(B + '/?nocache=' + uuid.uuid4().hex[:6])
        pg.wait_for_selector('#acct .acct-avatar', timeout=15000)
        print('avatar shown:', pg.inner_text('#acct .acct-avatar'))
        keys = [f'battleships_day150', 'krugozor-ru_day151']
        pg.wait_for_function('k => k.every(x => localStorage.getItem(x))', arg=keys, timeout=15000)
        for k in keys:
            print(k, 'in localStorage:', bool(pg.evaluate('k => localStorage.getItem(k)', k)))
        # signed-out fresh browser: «Войти» visible without ?acct=1
        ctx2 = br.new_context(); pg2 = ctx2.new_page()
        pg2.goto(B + '/?nocache=' + uuid.uuid4().hex[:6])
        pg2.wait_for_selector('#acct .acct-signin', timeout=15000)
        print('signed-out button:', pg2.inner_text('#acct .acct-signin'))
        br.close()
except Exception as e:
    ok = False
    print('FAIL', repr(e)[:300])
finally:
    print('delete', call(toks[0], 'POST', '/api/delete-account', {'confirm': 'DELETE'}))
print('OK' if ok else 'NOT OK')
