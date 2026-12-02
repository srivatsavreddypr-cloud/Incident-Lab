"""Run against an owned local test store; creates clearly labeled test orders."""
import http.cookiejar,json,secrets,time,urllib.request,urllib.error
from pathlib import Path
BASE='http://127.0.0.1:8900'
jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar));csrf=None

def call(path,payload=None,opener=client):
    headers={'Content-Type':'application/json'}
    if csrf:headers['X-CSRF-Token']=csrf
    req=urllib.request.Request(BASE+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    with opener.open(req,timeout=30) as res:return json.load(res)

def wait_complete(statuses,timeout=70):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=call('/api/lab/state')
        if value['status'] in statuses:return value
        if value['status']=='failed':raise AssertionError(value.get('error'))
        time.sleep(.25)
    raise TimeoutError('Experiment did not finish')

def main():
    global csrf
    cfg=call('/api/config');csrf=cfg['csrf'];tag=secrets.token_hex(4)
    user=call('/api/register',{'name':'QA Test Customer','email':f'qa-{tag}@local.test','password':secrets.token_urlsafe(16)})['user']
    catalog=call('/api/catalog');product=next(p for p in catalog if p['id']=='bottle')
    call('/api/cart',{'product_id':'bottle','qty':1,'user_id':'another-customer'})
    key='qa-checkout-'+tag
    order=call('/api/checkout',{'request_key':key,'total':1})
    repeated=call('/api/checkout',{'request_key':key})
    assert order['id']==repeated['id'] and repeated['replayed']
    assert order['total']==product['price']
    assert len(call('/api/orders'))==1
    assert next(p for p in call('/api/catalog') if p['id']=='bottle')['stock']==product['stock']-1
    try:call('/api/orders',opener=urllib.request.build_opener())
    except urllib.error.HTTPError as exc:assert exc.code==401
    else:raise AssertionError('Unauthenticated order access')
    result={'database':cfg['backend'],'commerce':{'registration':True,'cart':True,'checkout':True,'idempotency':True,'server_price':True,'stock_decrement':True,'unauthenticated_orders_rejected':True},'experiments':[]}
    for fault in ['healthy','inventory_delay','database_delay','payment_failure','checkout_failure']:
        print('Running actual HTTP experiment:',fault,flush=True)
        call('/api/lab/start',{'fault':fault})
        state=wait_complete({'complete','awaiting_recovery'})
        report=state['report'];item={'fault':fault,**report['evaluation'],'legacy_status':report['legacy_model']['status'],
            'trace_root':report['measured']['root'],'observed_gateway_last_ms':report['telemetry'][-1]['services']['gateway']['latency_ms']}
        if state['status']=='awaiting_recovery':
            call('/api/lab/recover',{'approved':True,'approval_token':state['approval_token']})
            state=wait_complete({'complete'});item['recovery']=state['recovery'];assert state['recovery']['verified']
        result['experiments'].append(item)
    target=Path('shopping/reports/real_world_evaluation.json');target.parent.mkdir(exist_ok=True,parents=True);target.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
