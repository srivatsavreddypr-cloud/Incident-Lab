"""Run against a live local server: python tests/http_smoke.py [port]."""
import json
import sys
import urllib.request
import urllib.error

base='http://127.0.0.1:'+str(int(sys.argv[1]) if len(sys.argv)>1 else 8765)
def call(path,data=None,token=None):
    headers={'Content-Type':'application/json'}
    if token: headers['X-CSRF-Token']=token
    request=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
    with urllib.request.urlopen(request,timeout=45) as response:
        return json.load(response)

def main():
    token=call('/api/config')['csrf_token']
    incident=call('/api/incidents',{'fault':'pool_exhaustion','seed':42},token)
    result=call('/api/investigate',{'id':incident['id']},token)
    payload={'id':incident['id'],'plan_token':result['plan_token'],'approved':True}
    assert call('/api/approve',payload,token)['recovered']
    try: call('/api/approve',payload,token)
    except urllib.error.HTTPError as error: assert error.code==400
    else: raise AssertionError('Approval replay was accepted')
    try: call('/api/incidents',{'fault':'healthy'})
    except urllib.error.HTTPError as error: assert error.code==403
    else: raise AssertionError('Missing request token was accepted')
    assert any(e['incident_id']==incident['id'] and e['kind']=='recovery_approved' for e in call('/api/audit'))
    print('HTTP smoke passed: inject, investigate, recovery, audit, approval replay, request token')

if __name__=='__main__':main()
