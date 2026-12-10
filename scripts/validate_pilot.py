from pathlib import Path
import requests,json,time,datetime
from dotenv import dotenv_values
import psycopg2
root=Path(r'__HINDSIGHT_ROOT__')
assert not str(root).startswith('__'),'Replace the root placeholder first (guide P1)'
e=dotenv_values(root/'config/server.env');headers={'Authorization':'Bearer '+e['HINDSIGHT_API_TENANT_API_KEY']};base='http://127.0.0.1:8888';bank='installation-test-'+datetime.date.today().strftime('%Y%m%d')
report={'started':datetime.datetime.now().astimezone().isoformat(),'bank':bank,'synthetic_test_data_only':True}
for i in range(60):
 try:
  r=requests.get(base+'/health',timeout=3)
  if r.status_code==200:break
 except requests.RequestException:pass
 time.sleep(2)
else:raise RuntimeError('API did not become healthy')
report['health']=r.json()
r=requests.get(base+'/v1/default/banks',timeout=10);assert r.status_code==401;report['unauthenticated_request_status']=r.status_code
r=requests.get(base+'/v1/default/banks',headers=headers,timeout=10);r.raise_for_status();report['authenticated_request_status']=r.status_code
items=[
 {'document_id':'installation-test-nebelstern','content':'Synthetic installation test data only: in the test project Nebelstern, the spare key is in the green cabinet next to the printer.','context':'synthetic installation validation','tags':['installation-test']},
 {'document_id':'installation-test-hafenlicht','content':'Synthetic installation test data only: in the test project Hafenlicht, maintenance starts on Tuesday at 2 pm.','context':'synthetic installation validation','tags':['installation-test']},
 {'document_id':'installation-test-mira','content':'Synthetic installation test data only: the fictional test person Mira collects historical maps.','context':'synthetic installation validation','tags':['installation-test']},
]
print('RETAIN_START',flush=True);start=time.monotonic()
r=requests.post(base+'/v1/default/banks/'+bank+'/memories',headers=headers,json={'items':items,'async':False},timeout=240)
report['retain_status']=r.status_code;report['retain_seconds']=round(time.monotonic()-start,2)
if not r.ok:
 report['retain_error']=r.text[:3000];(root/'logs/pilot-results.json').write_text(json.dumps(report,indent=2),encoding='utf-8');raise RuntimeError('Retain failed: '+str(r.status_code)+' '+r.text[:1000])
report['retain']=r.json();assert report['retain']['success'];print('RETAIN_OK',json.dumps(report['retain']),flush=True)
pg=dotenv_values(root/'config/postgresql.env');conn=psycopg2.connect(host='127.0.0.1',dbname='hindsight',user='hindsight',password=pg['PG_APP_PASSWORD'])
with conn.cursor() as cur:
 cur.execute('SELECT document_id,count(*) FROM memory_units WHERE bank_id=%s GROUP BY document_id',[bank]);counts=dict(cur.fetchall());assert all(counts.get(i['document_id'],0)>0 for i in items),counts
report['persisted_memory_counts']=counts;conn.close()
start=time.monotonic();r=requests.post(base+'/v1/default/banks/'+bank+'/memories/recall',headers=headers,json={'query':'Where is the spare key for Nebelstern kept?','budget':'low','max_tokens':800,'types':['world','experience','observation']},timeout=180);r.raise_for_status();result=r.json();report['recall_seconds']=round(time.monotonic()-start,2);report['recall']=result
texts=' '.join(x.get('text','') for x in result.get('results',[])).lower()
assert any(w in texts for w in ('cabinet','cupboard')) and any(w in texts for w in ('printer','green')),json.dumps(result)[:2000]
report['paraphrase_recall']='passed'
(root/'logs/pilot-results.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print('PILOT_OK',json.dumps({'retain_seconds':report['retain_seconds'],'recall_seconds':report['recall_seconds'],'persisted_memory_counts':counts,'recall_results':len(result.get('results',[])),'paraphrase_recall':'passed'}),flush=True)
