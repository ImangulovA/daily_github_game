# B2 + B4 live check on imangulov.uk.
# B2: anonymous progress in a browser is carried into the account at sign-in.
# B4: a second browser of the same account sees it; records from the other
#     device land in the first browser too.
# Temp user + 2 sessions in D1; cleanup: hide result rows + /api/delete-account.
import os, json, secrets, hashlib, uuid, time, subprocess, urllib.request
os.environ.setdefault('SSL_CERT_FILE', __import__('certifi').where())
from playwright.sync_api import sync_playwright

B = 'https://imangulov.uk'
ACC = 'G:/My Drive/personal_projects/games-accounts'
uid = 'tmp-' + uuid.uuid4().hex[:12]; now = int(time.time() * 1000)
toks = [secrets.token_urlsafe(30) for _ in range(2)]


def d1(sql):
    r = subprocess.run(['npx.cmd', 'wrangler', 'd1', 'execute', 'games-accounts', '--remote', '--command', sql],
                       cwd=ACC, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('d1 rc', r.returncode, r.stderr[-300:] if r.returncode else '')


d1(f"INSERT INTO users(id,name,created_at) VALUES('{uid}','Temp b2b4',{now});" + ''.join(
    f"INSERT INTO sessions(token_hash,id,user_id,created_at,last_seen,user_agent) VALUES('{hashlib.sha256(t.encode()).hexdigest()}','{uuid.uuid4().hex}','{uid}',{now},{now},'b2b4-{i}');"
    for i, t in enumerate(toks)))


def call(tok, method, path, body=None):
    req = urllib.request.Request(B + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Cookie': 'acct=' + tok, 'X-Acct': '1', 'Origin': B,
                                          'Content-Type': 'text/plain', 'User-Agent': 'b2b4-check'})
    try:
        with urllib.request.urlopen(req) as f:
            return f.status, json.loads(f.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200]


def blob(ms):
    return json.dumps({'started': True, 'finished': True, 'finishedAt': now, 'elapsedMs': ms,
                       'live': False, 'state': None, 'result': {'ms': ms}, 'updatedAt': now})


def cookie(ctx, tok):
    ctx.add_cookies([{'name': 'acct', 'value': tok, 'domain': 'imangulov.uk', 'path': '/api',
                      'secure': True, 'httpOnly': True, 'sameSite': 'Lax'}])


res = {}
try:
    # device "phone" (session A, via API) already has battleships day 150 in the account
    s, _ = call(toks[0], 'POST', '/api/sync', {'game': 'battleships', 'since': 0, 'records': [
        {'day': 150, 'blob': blob(61000), 'finished': True, 'finishedAt': now, 'updatedAt': now}]})
    print('A push battleships/150', s)

    with sync_playwright() as p:
        br = p.chromium.launch()
        # browser 1: plays anonymously (day 151 in localStorage), then signs in (cookie B)
        c1 = br.new_context(); g1 = c1.new_page()
        g1.goto(B + '/battleships/?nc=' + uuid.uuid4().hex[:6], wait_until='networkidle')
        g1.evaluate("b => localStorage.setItem('battleships_day151', b)", blob(72000))
        cookie(c1, toks[1])
        g1.goto(B + '/battleships/?nc=' + uuid.uuid4().hex[:6], wait_until='networkidle')
        try:
            g1.wait_for_function("() => localStorage.getItem('battleships_day150')", timeout=15000)
            res['B4 pull into browser1 (day150)'] = True
        except Exception:
            res['B4 pull into browser1 (day150)'] = False
        time.sleep(4)
        # server must now hold the anonymous day 151
        days, cur = set(), ''
        while True:
            s, j = call(toks[0], 'GET', '/api/pull-all' + (f'?cursor={cur}' if cur else ''))
            days |= {(r['game'], r['day']) for r in j['records']}
            if not j.get('next'): break
            cur = j['next']
        res['B2 anon day151 on server'] = ('battleships', 151) in days
        print('server records:', sorted(days))

        # browser 2: clean, same account (session A) -> sees both days
        c2 = br.new_context(); cookie(c2, toks[0]); g2 = c2.new_page()
        g2.goto(B + '/battleships/?nc=' + uuid.uuid4().hex[:6], wait_until='networkidle')
        try:
            g2.wait_for_function("() => localStorage.getItem('battleships_day150') && localStorage.getItem('battleships_day151')", timeout=15000)
            res['B4 browser2 sees 150+151'] = True
        except Exception:
            res['B4 browser2 sees 150+151'] = False
        # archive shows them solved? count done cells
        g2.goto(B + '/battleships/archive?nc=' + uuid.uuid4().hex[:6], wait_until='networkidle')
        time.sleep(2)
        g2.screenshot(path=os.path.join(os.path.dirname(__file__), 'b4_archive_browser2.png'), full_page=True)
        br.close()
except Exception as e:
    res['exception'] = repr(e)[:300]
finally:
    d1(f"UPDATE results SET hidden=1 WHERE user_id='{uid}';")
    print('delete', call(toks[0], 'POST', '/api/delete-account', {'confirm': 'DELETE'}))
for k, v in res.items():
    print(k, '->', v)
