import os, json, time, urllib.request, urllib.parse, urllib.error, sys
BASE='https://www.genrank.com/api/v2'
key=os.environ.get('GENRANK_API_KEY')
if not key:
    sys.exit('missing key')
def get(path, out):
    url=BASE+path
    req=urllib.request.Request(url, headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'buy-or-skip-receipt/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body=r.read()
            hdr={k:v for k,v in r.headers.items() if k.lower().startswith('x-') or k.lower() in ('content-type','date')}
            open(out,'wb').write(body)
            print(path, r.status, len(body), hdr.get('X-RateLimit-Remaining'), hdr.get('X-Quota-Remaining'), hdr.get('X-Quota-Month-Remaining'), flush=True)
    except urllib.error.HTTPError as e:
        print(path, 'HTTP', e.code, e.read()[:500], flush=True)
        raise
for path,name in [('/runs?language=ko','runs.json'),('/categories?language=ko&limit=1000','categories.json'),('/sources?language=ko','sources.json'),('/models?language=ko','models.json')]:
    get(path, 'data/raw/'+name)
    time.sleep(7)
