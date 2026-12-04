import os, sys, json, secrets, hashlib, uuid, time, subprocess, urllib.request, re
os.environ.setdefault('SSL_CERT_FILE', __import__('certifi').where())
B = 'https://imangulov.uk'
uid = 'tmp-' + uuid.uuid4().hex[:12]; now = int(time.time()*1000)
toks = [secrets.token_urlsafe(30) for _ in range(2)]
sql = f"INSERT INTO users(id,name,created_at) VALUES('{uid}','Temp step5',{now});" + ''.join(
  f"INSERT INTO sessions(token_hash,id,user_id,created_at,last_seen,user_agent) VALUES('{hashlib.sha256(t.encode()).hexdigest()}','{uuid.uuid4().hex}','{uid}',{now},{now},'step5-{i}');" for i,t in enumerate(toks))
cwd = 'G:/My Drive/personal_projects/games-accounts'
r = subprocess.run(['npx.cmd','wrangler','d1','execute','games-accounts','--remote','--command',sql], cwd=cwd, capture_output=True, text=True)
print('d1 insert rc', r.returncode, r.stderr[-300:] if r.returncode else '')
def call(tok, method, path, body=None):
    req = urllib.request.Request(B+path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={'Cookie': 'acct='+tok, 'X-Acct':'1', 'Origin':B, 'Content-Type':'text/plain', 'User-Agent':'step5-check'})
    try:
        with urllib.request.urlopen(req) as f: return f.status, json.loads(f.read() or b'null')
    except urllib.error.HTTPError as e: return e.code, e.read()[:200]
ok = True
try:
    print('me', call(toks[0],'GET','/api/me')[0])
    for game, day in [('battleships', 150), ('train-tracks', 151)]:
        blob = json.dumps({'started':True,'finished':True,'finishedAt':now,'elapsedMs':61000,'live':False,'state':None,'result':{'ms':61000},'updatedAt':now})
        s, a = call(toks[0],'POST','/api/sync',{'game':game,'since':0,'records':[{'day':day,'blob':blob,'finished':True,'finishedAt':now,'updatedAt':now}]})
        s2, b = call(toks[1],'POST','/api/sync',{'game':game,'since':0,'records':[]})
        got = [x for x in (b or {}).get('records',[]) if x['day']==day and x['finished']]
        print(game, 'A push', s, 'B pull', s2, 'B sees day', day, bool(got))
        ok &= bool(got)
finally:
    print('delete', call(toks[0],'POST','/api/delete-account',{'confirm':'DELETE'}))
# header: bundle of each game contains AccountButton/acct code
for path in ['/battleships/', '/train_tracks/', '/train-tracks/']:
    try:
        html = urllib.request.urlopen(urllib.request.Request(B+path, headers={'User-Agent':'step5-check'})).read().decode()
    except Exception as e: print(path, e); continue
    js = set(re.findall(r'(?:/[\w\-/.]+)?_app/immutable/[\w\-/.]+\.js', html))
    hit = False
    for j in js:
        u = j if j.startswith('/') else path + j
        src = urllib.request.urlopen(urllib.request.Request(B+u, headers={'User-Agent':'step5-check'})).read().decode('utf-8','ignore')
        if 'acct:synced' in src or '/api/me' in src: hit = True
    print(path, 'page 200, entry chunks', len(js), 'account code in entry chunks:', hit)
print('SYNC OK' if ok else 'SYNC FAIL')
