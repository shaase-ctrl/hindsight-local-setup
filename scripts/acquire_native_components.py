from pathlib import Path, PurePosixPath
import urllib.request, hashlib, json, zipfile, shutil, subprocess
root=Path(r'__HINDSIGHT_ROOT__'); downloads=root/'downloads'
assert not str(root).startswith('__'),'Replace the root placeholder first (guide P1)'
url='https://sbp.enterprisedb.com/getfile.jsp?fileid=1260609'
archive=downloads/'postgresql-18.6-windows-x64.zip'
if not archive.exists():
 with urllib.request.urlopen(url,timeout=180) as response, archive.open('wb') as out:
  assert response.headers.get('Content-Type','').split(';')[0] not in ['text/html','text/plain'],'Unexpected PostgreSQL download format'
  while data:=response.read(1024*1024):out.write(data)
dest=root/'postgresql/18.6';dest.mkdir(exist_ok=True)
with zipfile.ZipFile(archive) as z:
 for item in z.infolist():
  parts=PurePosixPath(item.filename).parts
  if item.is_dir() or len(parts)<3 or parts[0]!='pgsql' or parts[1] not in ['bin','lib','share']:continue
  assert '..' not in parts and not PurePosixPath(item.filename).is_absolute()
  target=dest.joinpath(*parts[1:]);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(item))
for file in [root/'postgresql/lib/vector.dll',*(root/'postgresql/share/extension').glob('vector*')]:
 rel=file.relative_to(root/'postgresql');target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(file,target)
version=subprocess.run([str(dest/'bin/postgres.exe'),'--version'],capture_output=True,text=True,check=True,creationflags=0x08000000).stdout.strip()
assert '18.6' in version,version
release_file=downloads/'winsw-release.json'
if not release_file.exists():
 with urllib.request.urlopen('https://api.github.com/repos/winsw/winsw/releases/tags/v2.12.0',timeout=30) as response:release_file.write_bytes(response.read())
release=json.loads(release_file.read_text())
asset=next(a for a in release['assets'] if a['name']=='WinSW-x64.exe')
wrapper=root/'app/HindsightService.exe'
if not wrapper.exists():
 with urllib.request.urlopen(asset['browser_download_url'],timeout=90) as response,wrapper.open('wb') as out:
  shutil.copyfileobj(response,out)
assert wrapper.stat().st_size==asset['size'],'WinSW size mismatch'
report={'postgres_version':version,'postgres_source':url,'postgres_archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'postgres_binary_root':str(dest),'vector_source':'same PostgreSQL major 18, pg0 vendor pgvector 0.8.5','winsw_release':release['tag_name'],'winsw_source':asset['browser_download_url'],'winsw_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest()}
(downloads/'native-components.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
