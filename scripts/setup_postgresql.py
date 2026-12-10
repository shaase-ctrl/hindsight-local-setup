from pathlib import Path
import os, json, secrets, subprocess, sqlite3, shutil, socket, time
from dotenv import dotenv_values
root=Path(r'__HINDSIGHT_ROOT__'); pg=root/'postgresql/18.6/bin';data=root/'postgresql/data';config=root/'config';logs=root/'logs'
NO=0x08000000
assert not str(root).startswith('__'),'Replace the root placeholder first (guide P1)'

def run(args,**kw):
 result=subprocess.run(list(map(str,args)),capture_output=True,text=True,encoding='utf-8',errors='replace',creationflags=NO,**kw)
 if result.returncode:raise RuntimeError(f'{Path(str(args[0])).name} failed ({result.returncode}): '+result.stdout+result.stderr)
 return result.stdout.strip()
who=run(['whoami','/user','/fo','csv','/nh']);import csv,io
sid=next(csv.reader(io.StringIO(who)))[1]
print(run(['icacls',root,'/inheritance:r','/grant:r',f'*{sid}:(OI)(CI)F','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F','*S-1-5-19:(OI)(CI)RX','*S-1-5-20:(OI)(CI)RX']))
config.mkdir(exist_ok=True);data.mkdir(exist_ok=False)
run(['icacls',data,'/inheritance:r','/grant:r',f'*{sid}:(OI)(CI)F','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F','*S-1-5-20:(OI)(CI)M'])
run(['icacls',logs,'/grant','*S-1-5-19:(OI)(CI)M','*S-1-5-20:(OI)(CI)M'])
run(['icacls',config,'/inheritance:r','/grant:r',f'*{sid}:(OI)(CI)F','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F','*S-1-5-19:(OI)(CI)RX'])
secretfile=config/'postgresql.env';assert not secretfile.exists()
admin=secrets.token_urlsafe(36);app=secrets.token_urlsafe(36)
secretfile.write_text(f'PG_ADMIN_PASSWORD={admin}\nPG_APP_PASSWORD={app}\n',encoding='utf-8')
pwfile=config/'initdb-password';pwfile.write_text(admin,encoding='utf-8')
with socket.socket() as s:assert s.connect_ex(('127.0.0.1',5432))!=0,'Port 5432 occupied'
print(run([pg/'initdb.exe','-D',data,'-U','postgres','--pwfile='+str(pwfile),'--auth=scram-sha-256','--encoding=UTF8','--locale=C'],timeout=90))
pwfile.unlink()
with (data/'postgresql.conf').open('a',encoding='utf-8') as f:
 f.write("\n# Hindsight local native service\nlisten_addresses = '127.0.0.1'\nport = 5432\npassword_encryption = 'scram-sha-256'\nlogging_collector = on\nlog_directory = 'log'\nlog_filename = 'postgresql-%Y-%m-%d.log'\nlog_rotation_age = '1d'\nlog_rotation_size = '20MB'\n")
print(run([pg/'pg_ctl.exe','register','-N','HindsightPostgreSQL','-D',data,'-S','auto','-U','NT AUTHORITY\\NetworkService']))
print(run(['sc.exe','description','HindsightPostgreSQL','Native PostgreSQL 18.6 with pgvector for local Hindsight']))
print(run(['sc.exe','failure','HindsightPostgreSQL','reset=','86400','actions=','restart/10000/restart/30000/restart/60000']))
print(run(['sc.exe','start','HindsightPostgreSQL']))
import psycopg2
from psycopg2 import sql
conn=None
for attempt in range(30):
 try:
  conn=psycopg2.connect(host='127.0.0.1',port=5432,dbname='postgres',user='postgres',password=admin,connect_timeout=3);break
 except psycopg2.OperationalError:time.sleep(1)
assert conn,'PostgreSQL did not become ready'
conn.autocommit=True
with conn.cursor() as cur:
 cur.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %s').format(sql.Identifier('hindsight')), [app])
 cur.execute('CREATE DATABASE hindsight OWNER hindsight')
conn.close()
conn=psycopg2.connect(host='127.0.0.1',dbname='hindsight',user='postgres',password=admin);conn.autocommit=True
with conn.cursor() as cur:
 for ext in ['vector','pg_trgm','unaccent']:cur.execute(sql.SQL('CREATE EXTENSION IF NOT EXISTS {}').format(sql.Identifier(ext)))
 cur.execute('SELECT version()');version=cur.fetchone()[0]
 cur.execute("SELECT extversion FROM pg_extension WHERE extname='vector'");vector=cur.fetchone()[0]
 cur.execute("SELECT '[1,2,3]'::vector <=> '[1,2,3]'::vector");distance=cur.fetchone()[0]
conn.close()
conn=psycopg2.connect(host='127.0.0.1',dbname='hindsight',user='hindsight',password=app)
with conn.cursor() as cur:cur.execute('SELECT current_user');assert cur.fetchone()[0]=='hindsight'
conn.close()
print(json.dumps({'service':'HindsightPostgreSQL','server_version':version,'vector_version':vector,'vector_distance_test':distance,'app_role_login':'ok','data':str(data),'secrets':'protected local config; values not logged'}))
