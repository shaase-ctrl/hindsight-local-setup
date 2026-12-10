from pathlib import Path
import os,json,subprocess,datetime,time
import psycopg2
from psycopg2 import sql
from dotenv import dotenv_values
root=Path(r'__HINDSIGHT_ROOT__')
assert not str(root).startswith('__'),'Replace the root placeholder first (guide P1)'
pg=root/'postgresql/18.6/bin';creds=dotenv_values(root/'config/postgresql.env');env=os.environ.copy();env['PGPASSWORD']=creds['PG_ADMIN_PASSWORD'];env['PGHOST']='127.0.0.1';env['PGPORT']='5432';env['PGUSER']='postgres'
backup=Path(r'__BACKUP_ROOT__')/('verified-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.dump')
conn=psycopg2.connect(host='127.0.0.1',user='postgres',password=creds['PG_ADMIN_PASSWORD'],dbname='hindsight');conn.set_session(isolation_level='REPEATABLE READ',readonly=True)
with conn.cursor() as cur:
 cur.execute('SELECT pg_export_snapshot()');snapshot=cur.fetchone()[0]
 cur.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename");tables=[r[0] for r in cur.fetchall()]
 counts={}
 for table in tables:cur.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table)));counts[table]=cur.fetchone()[0]
 result=subprocess.run([str(pg/'pg_dump.exe'),'-Fc','--snapshot='+snapshot,'-d','hindsight','-f',str(backup)],env=env,capture_output=True,text=True,creationflags=0x08000000,timeout=120)
 assert result.returncode==0,result.stderr
conn.close()
admin=psycopg2.connect(host='127.0.0.1',user='postgres',password=creds['PG_ADMIN_PASSWORD'],dbname='postgres');admin.autocommit=True
validation='hindsight_restore_validation_'+datetime.datetime.now().strftime('%Y%m%d%H%M%S')
with admin.cursor() as cur:
 cur.execute('SELECT 1 FROM pg_database WHERE datname=%s',[validation]);assert not cur.fetchone(),'Validation DB already exists; do not overwrite'
 cur.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(validation)))
admin.close()
r=subprocess.run([str(pg/'pg_restore.exe'),'--exit-on-error','--no-owner','--no-privileges','-d',validation,str(backup)],env=env,capture_output=True,text=True,creationflags=0x08000000,timeout=180)
assert r.returncode==0,r.stderr
restored=psycopg2.connect(host='127.0.0.1',user='postgres',password=creds['PG_ADMIN_PASSWORD'],dbname=validation)
with restored.cursor() as cur:
 for table,n in counts.items():
  cur.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table)));actual=cur.fetchone()[0];assert actual==n,(table,n,actual)
 cur.execute("SELECT count(*) FROM pg_indexes WHERE schemaname='public'");indexes=cur.fetchone()[0]
 cur.execute("SELECT extversion FROM pg_extension WHERE extname='vector'");vector=cur.fetchone()[0]
restored.close()
report={'backup':str(backup),'snapshot_consistent':True,'restored_database':validation,'tables_compared':len(tables),'all_row_counts_equal':True,'restored_indexes':indexes,'vector_version':vector,'source_memory_units':counts.get('memory_units'),'database_retained_for_validation':True}
import hashlib
report['sha256']=hashlib.sha256(backup.read_bytes()).hexdigest()
(root/'logs/backup-restore-validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8');backup.with_suffix('.dump.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
