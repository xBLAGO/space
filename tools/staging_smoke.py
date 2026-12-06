"""Local Docker scripted smoke; NOT live-model qualification."""
import argparse
import http.client
import json
from pathlib import Path
from urllib.parse import urlsplit


def run(origin,source,invite):
    url=urlsplit(origin);assert url.hostname in ('127.0.0.1','localhost') and url.scheme=='http'
    cookies={};csrf={}
    def request(method,path,data=None,who='A',headers=None):
        client=http.client.HTTPConnection(url.hostname,url.port,timeout=60)
        h={'Origin':origin,'Content-Type':'application/json'}
        if who in cookies:h['Cookie']=cookies[who]
        if who in csrf:h['X-CSRF-Token']=csrf[who]
        h.update(headers or {});client.request(method,path,json.dumps(data) if data is not None else None,h)
        response=client.getresponse();raw=response.read()
        if response.getheader('Set-Cookie'):cookies[who]=response.getheader('Set-Cookie').split(';')[0]
        status=response.status;client.close()
        return status,json.loads(raw) if raw.startswith(b'{') else raw.decode()
    status,version=request('GET','/staging/version');assert status==200 and version['source_sha']==source and version['provider']=='scripted'
    status,page=request('GET','/app');assert status==200 and source in page and 'staging-version' in page and 'telegram.org' not in page
    assert request('GET','/api/v1/me')[0]==401
    for who in ('A','B'):
        status,body=request('POST','/api/v1/auth/register',{'username':'synthetic_staging_'+who,'password':'synthetic-staging-password','invite':invite},who)
        assert status==200;csrf[who]=body['csrf']
    assert request('POST','/api/v1/chat/messages',{'text':'Привет'},headers={'Origin':'https://example.invalid'})[0]==403
    assert request('POST','/api/v1/chat/messages',{'text':'Привет'},headers={'X-CSRF-Token':'wrong'})[0]==403
    status,body=request('POST','/api/v1/chat/messages',{'text':'Почему образуется радуга?'})
    assert status==200 and 'SCRIPTED CI RESPONSE' in body['reply']
    assert len(request('GET','/api/v1/chat/messages')[1]['messages'])==2
    assert request('GET','/api/v1/chat/messages',who='B')[1]['messages']==[]
    assert request('POST','/telegram/anything',{})[0]==404
    assert request('POST','/api/v1/economy/payment-requests',{})[0]==404
    assert request('POST','/api/v1/auth/link-code',{})[0]==404
    assert request('POST','/api/v1/auth/logout',{})[0]==200
    assert request('GET','/api/v1/me')[0]==401
    status,body=request('POST','/api/v1/auth/login',{'username':'synthetic_staging_A','password':'synthetic-staging-password'})
    assert status==200;csrf['A']=body['csrf'];assert len(request('GET','/api/v1/chat/messages')[1]['messages'])==2
    return {'docker_smoke':'PASS','provider':'SCRIPTED NOT LIVE','source_sha':source,'checks':15,'live_qwen':'NOT EXECUTED'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--origin',required=True);p.add_argument('--source',required=True);p.add_argument('--invite',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=run(a.origin,a.source,a.invite);a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':main()
