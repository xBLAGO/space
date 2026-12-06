"""Actual new private Space HTTP acceptance. Never operates on previous Space."""
import http.cookiejar,json,secrets,urllib.request,urllib.error,uuid,ssl
from pip._vendor import certifi
from pathlib import Path
from urllib.parse import urlsplit
from huggingface_hub import get_token,HfApi
SPACE='RomanMaloev/blago-staging-help53';HOST='romanmaloev-blago-staging-help53.hf.space';ORIGIN='https://'+HOST
SOURCE='0066c929bbb2c76ac271a4fe56684b3c7a5ccaa4';RUNTIME='65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79'
ROOT=Path('/Users/roman/Library/Application Support/BLAGO/help53-new-private-space');PRIVATE=ROOT/'operator-private.json';OUT=Path('/tmp/blago-help53-ci-package/actual-http.json')
rows=[];checks=[];token=get_token()
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('Redirect refused: no token forwarding')
class Actor:
    def __init__(self):self.jar=http.cookiejar.CookieJar();self.client=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())),urllib.request.HTTPCookieProcessor(self.jar));self.csrf=None
    def call(self,path,body=None,expected=200):
        assert path.startswith('/') and not path.startswith('//')
        headers={'Authorization':'Bearer '+token,'Origin':ORIGIN,'Sec-Fetch-Site':'same-origin'}
        if body is not None:
            headers['Content-Type']='application/json'
            if self.csrf:headers['X-CSRF-Token']=self.csrf
        req=urllib.request.Request(ORIGIN+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
        try:response=self.client.open(req,timeout=60)
        except urllib.error.HTTPError as error:response=error
        raw=response.read();content=response.headers.get('Content-Type','');status=response.code
        rows.append({'method':'GET' if body is None else 'POST','path':path,'status':status,'content_type':content,'redirect':False})
        if status!=expected or 'application/json' not in content:raise ValueError('Unexpected HTTP status/type for '+path+': '+str(status))
        data=json.loads(raw)
        return data

def check(name,condition,actual):
    checks.append({'check':name,'status':'PASS' if condition else 'FAIL','actual':actual})
    if not condition:raise ValueError('Acceptance assertion failed: '+name)

def main():
    api=HfApi(token=True);info=api.space_info(SPACE)
    assert info.id==SPACE and info.author=='RomanMaloev' and info.private is True and info.sdk=='docker'
    private=json.loads(PRIVATE.read_text());assert private['space']==SPACE and private['source_sha']==SOURCE and not private['accounts']
    a,b,c=[Actor() for _ in range(3)]
    health=a.call('/healthz');check('exact_runtime',health['source_sha']==SOURCE and health['runtime_source_sha']==RUNTIME and health['provider']=='scripted',health)
    for role,actor in [('A',a),('Б',b),('В',c)]:
        username='help53_'+{'A':'a','Б':'b','В':'v'}[role]+'_synthetic';password=secrets.token_urlsafe(24)
        private['accounts'][role]={'username':username,'password':password}
        PRIVATE.write_text(json.dumps(private,ensure_ascii=False,indent=2))
        result=actor.call('/api/v1/auth/register',{'username':username,'password':password,'invite':private['invitation']});actor.csrf=result['csrf']
        actor.call('/api/v1/me');memory=actor.call('/api/v1/memory')
        check('new_empty_memory_'+role,memory['facts']=={},'empty facts, /me 200')
        cookie=next(x for x in actor.jar if x.name=='blago_session')
        check('secure_cookie_'+role,cookie.secure and cookie.path=='/' and cookie._rest.get('SameSite')=='None' and 'Partitioned' in cookie._rest,{'Secure':cookie.secure,'SameSite':cookie._rest.get('SameSite'),'Partitioned':'Partitioned' in cookie._rest,'Path':cookie.path})
    codes={role:actor.call('/api/v1/help/code')['code'] for role,actor in [('Б',b),('В',c)]}
    reply=a.call('/api/v1/chat/messages',{'text':'Ищу человека, который научит паять'})
    check('chat_is_explicitly_scripted',reply['help_suggestion']['text']=='Ищу человека, который покажет основы пайки',{'reply':reply['reply'],'help_suggestion':reply['help_suggestion']})
    old='Ищу человека, который покажет основы пайки. Встреча нужна вечером. Город: Тула.'
    rid=a.call('/api/v1/help/drafts',{'text':old,'audience':[codes['Б']],'key':'actual-help53-'+uuid.uuid4().hex},201)['id']
    def item(actor=a):return actor.call('/api/v1/help/requests/'+rid)
    def prepare(actor,action,args=None):return actor.call('/api/v1/help/prepare',{'rid':rid,'version':item(actor)['version'],'action':action,'args':args or {}})
    def commit(actor,preview):return actor.call('/api/v1/help/commit',{'challenge':preview['challenge'],'confirmation':'ПОДТВЕРЖДАЮ'})
    for actor in (b,c):actor.call('/api/v1/help/requests/'+rid,expected=404)
    p=prepare(a,'publish');transition=a.call('/api/v1/help/begin-edit',{'rid':rid,'version':1,'key':'edit-help53-'+uuid.uuid4().hex})
    check('edit_ack_private_v2',transition['editing_allowed'] and item()['state']=='DRAFT' and item()['version']==2,transition)
    a.call('/api/v1/help/commit',{'challenge':p['challenge'],'confirmation':'ПОДТВЕРЖДАЮ'},409)
    for actor in (b,c):actor.call('/api/v1/help/requests/'+rid,expected=404)
    final='Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.'
    commit(a,prepare(a,'revise',{'text':final,'audience':[codes['В']]}))
    preview=prepare(a,'publish');published=commit(a,preview);again=commit(a,preview)
    target=item(c)
    check('exact_preview_and_recipient_text',preview['request']['text']==target['text']==final and published==again,{'id':rid,'text':target['text'],'state':target['state'],'version':target['version'],'repeat_same_receipt':published==again})
    b.call('/api/v1/help/requests/'+rid,expected=404)
    check('previous_recipient_has_empty_feed',b.call('/api/v1/help/requests')['items']==[],'Б GET404 and empty feed')
    commit(c,prepare(c,'offer',{'note':'Синтетическое предложение: покажу основы на учебной плате.'}))
    offer=item()['offers'][0]['id'];commit(a,prepare(a,'accept',{'offer_id':offer}))
    first=commit(a,prepare(a,'confirm'));last=commit(c,prepare(c,'confirm'))
    check('two_party_completed',first['state']=='AWAITING_CONFIRMATION' and last['state']=='COMPLETED',{'first':first['state'],'last':last['state'],'completed_owned':a.call('/api/v1/help/requests')['completed_owned']})
    for role,actor in [('A',a),('Б',b),('В',c)]:
        actor.call('/api/v1/auth/logout',{});actor.call('/api/v1/me',expected=401)
        credentials=private['accounts'][role]
        result=actor.call('/api/v1/auth/login',credentials);actor.csrf=result['csrf'];actor.call('/api/v1/me')
    private['status']='ACCEPTANCE_COMPLETE';PRIVATE.write_text(json.dumps(private,ensure_ascii=False,indent=2))
    return {'status':'PASS','space':SPACE,'hf_commit':info.sha,'source_sha':SOURCE,'runtime_source_sha':RUNTIME,'checks':checks,'http':rows,'accounts':['A','Б','В'],'credentials':'private local operator file; not in report','provider':'SCRIPTED NOT LIVE','physical_devices':'NOT EXECUTED','normal_HF_iframe_browser':'NOT EXECUTED; authenticated independent HTTP cookie jars','Help_request_id':rid}

if __name__=='__main__':
    try:report=main()
    except Exception as exc:report={'status':'FAIL','error_type':type(exc).__name__,'error':str(exc) if isinstance(exc,ValueError) else type(getattr(exc,'reason',None)).__name__ if isinstance(exc,urllib.error.URLError) else 'details suppressed','checks':checks,'http':rows,'action':'STOP; do not recreate accounts or rebuild blindly'}
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':report['status'],'checks':len(checks),'report':str(OUT)}));raise SystemExit(0 if report['status']=='PASS' else 1)
