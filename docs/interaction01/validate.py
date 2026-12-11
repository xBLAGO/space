"""Offline documentation validation only: no BLAGO runtime/SQLite/network."""
import argparse
import hashlib
import json
from pathlib import Path
from jsonschema import Draft202012Validator,FormatChecker
from referencing import Registry,Resource

ROOT=Path(__file__).resolve().parent


def validators():
    schemas=[json.loads(p.read_text()) for p in ROOT.glob('*.schema.json')]
    for schema in schemas:Draft202012Validator.check_schema(schema)
    registry=Registry().with_resources((s['$id'],Resource.from_contents(s)) for s in schemas)
    # No retrieval callback: unregistered external refs cannot make network calls.
    return {name:Draft202012Validator(json.loads((ROOT/(name+'.schema.json')).read_text()),registry=registry,format_checker=FormatChecker()) for name in ('block','event','response')}


def semantic_block(block):
    if block['confirmation']['text_sha256']!=hashlib.sha256(block['text'].encode('utf-8')).hexdigest():raise ValueError('text digest mismatch')
    if sorted(block['audience_codes'])!=block['audience_codes']:raise ValueError('noncanonical audience order')
    if block['text'] not in block['fallback']['text'] or not all(c in block['fallback']['text'] for c in block['audience_codes']):raise ValueError('fallback omits exact text/audience')


def semantic_event(event,block):
    if event['type'] not in ('help.confirm_publication','help.confirm_revision'):return
    if block['freshness']!='current':raise ValueError('stale/unknown block is not authority')
    operation='publish' if event['type']=='help.confirm_publication' else 'revise'
    if block['operation']!=operation:raise ValueError('preview operation mismatch')
    keys=[('block_id',block['block_id']),('block_revision',block['revision']),('request_id',block['request']['id']),('expected_draft_version',block['request']['draft_version'])]
    if any(event[k]!=value for k,value in keys):raise ValueError('event/block/version mismatch')
    consent=event['payload']['confirmation']
    if consent['audience_codes']!=block['audience_codes'] or consent['preview_ref']!=block['confirmation']['preview_ref'] or consent['text_sha256']!=block['confirmation']['text_sha256']:raise ValueError('consent binding mismatch')


def validate_all():
    vs=validators();block=json.loads((ROOT/'examples/block-preview.json').read_text());positive=[];negative=[]
    for path in sorted((ROOT/'examples').glob('*.json')):
        d=json.loads(path.read_text());vs[d['kind']].validate(d)
        if d['kind']=='block':semantic_block(d)
        if d['kind']=='response' and 'block' in d:semantic_block(d['block'])
        if d['kind']=='event':semantic_event(d,json.loads((ROOT/'examples/block-revision-preview.json').read_text()) if d['type']=='help.confirm_revision' else block)
        positive.append({'file':str(path.relative_to(ROOT)),'status':'PASS'})
    for path in sorted((ROOT/'negative').glob('*.json')):
        case=json.loads(path.read_text());d=case['document'];rejected=False
        try:
            vs[case['schema']].validate(d)
            if case['schema']=='block':semantic_block(d)
            if case.get('semantic_block'):semantic_event(d,json.loads((ROOT/'examples'/case['semantic_block']).read_text()))
        except Exception as exc:
            # Schema and intended semantic rejections only; bad references are errors.
            from jsonschema.exceptions import ValidationError
            if not isinstance(exc,(ValueError,ValidationError)):raise
            rejected=True
        if not rejected:raise ValueError('negative fixture accepted: '+path.name)
        negative.append({'file':str(path.relative_to(ROOT)),'status':'PASS rejected'})
    # Explicit preference set/reset are different operations; changing current
    # presentation has no persistence or Help side effect in the contract.
    prefset=json.loads((ROOT/'examples/event-preference-set.json').read_text());prefreset=json.loads((ROOT/'examples/event-preference-reset.json').read_text())
    if prefset['event_id']==prefreset['event_id'] or prefset['idempotency_key']==prefreset['idempotency_key']:raise ValueError('preference operations share replay identity')
    mapping=json.loads((ROOT/'a2ui-mapping.json').read_text());action=mapping['userAction'];event=action['context']
    if set(action)!={'name','surfaceId','sourceComponentId','timestamp','context'} or action['surfaceId']!=event['block_id'] or action['name']!='blago.help.confirm_publication':raise ValueError('mapping fields')
    if event!=mapping['mapped_blago_event']:raise ValueError('mapping changes event')
    vs['event'].validate(event);semantic_event(event,block)
    button=json.loads((ROOT/'examples/event-button.json').read_text());text=json.loads((ROOT/'examples/event-text-confirm.json').read_text())
    if {k:v for k,v in button.items() if k!='input_channel'}!={k:v for k,v in text.items() if k!='input_channel'}:raise ValueError('text/button semantics differ')
    return {'status':'PASS','protocol_version':'0.1','positive':positive,'negative':negative,'mapping_shape':'PASS; not official full conformance','text_button_event_equivalence':'PASS fixture only','runtime_implemented':False,'browser_Telegram_A2UI_interoperability':'NOT EXECUTED'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);args=p.parse_args();result=validate_all()
    if args.output:args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
