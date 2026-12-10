"""Extract vendor-bundled native PostgreSQL/pgvector; never start pg0."""
from pathlib import Path, PurePosixPath
import urllib.request, json, hashlib, zipfile, io, struct, zlib, tarfile, subprocess
root=Path(r'__HINDSIGHT_ROOT__'); dest=root/'postgresql'; downloads=root/'downloads'
assert not str(root).startswith('__'),'Replace the root placeholder first (guide P1)'
meta=json.load(urllib.request.urlopen('https://pypi.org/pypi/pg0-embedded/0.15.2/json',timeout=30))
asset=next(x for x in meta['urls'] if x['filename'].endswith('win_amd64.whl'))
wheel=downloads/asset['filename']
if not wheel.exists():
 with urllib.request.urlopen(asset['url'],timeout=120) as response, wheel.open('wb') as output:
  while chunk:=response.read(1024*1024):output.write(chunk)
assert hashlib.sha256(wheel.read_bytes()).hexdigest()==asset['digests']['sha256'],'Wheel hash mismatch'
with zipfile.ZipFile(wheel) as z:
 name=next(n for n in z.namelist() if n.endswith('/bin/pg0.exe'))
 blob=z.read(name)
archive=None;offset=0
while True:
 offset=blob.find(b'PK\x05\x06',offset)
 if offset<0:break
 try:
  values=struct.unpack_from('<4s4H2LH',blob,offset)
  _,disk,start_disk,entries_disk,entries_total,cd_size,cd_offset,comment=values
  begin=offset-cd_size-cd_offset;end=offset+22+comment
  if disk==start_disk==0 and entries_disk==entries_total and begin>=0:
   candidate=zipfile.ZipFile(io.BytesIO(blob[begin:end]))
   if any(n.endswith('bin/postgres.exe') for n in candidate.namelist()):archive=candidate;break
 except (ValueError,struct.error,zipfile.BadZipFile):pass
 offset+=4
assert archive,'Bundled PostgreSQL ZIP not found'
pgname=next(n for n in archive.namelist() if n.endswith('bin/postgres.exe'))
prefix=pgname[:-len('bin/postgres.exe')]
count=0
for member in archive.infolist():
 if not member.filename.startswith(prefix) or member.is_dir():continue
 relative=PurePosixPath(member.filename[len(prefix):])
 assert not relative.is_absolute() and '..' not in relative.parts
 assert (member.external_attr>>16)&0o170000 != 0o120000,'Unexpected ZIP symlink'
 target=dest.joinpath(*relative.parts);target.parent.mkdir(parents=True,exist_ok=True)
 target.write_bytes(archive.read(member));count+=1
found=False;offset=0;vector_count=0
while True:
 offset=blob.find(b'\x1f\x8b\x08',offset)
 if offset<0:break
 try:
  payload=zlib.decompressobj(31).decompress(blob[offset:],50*1024*1024)
  with tarfile.open(fileobj=io.BytesIO(payload),mode='r:') as tar:
   members=tar.getmembers()
   if any(x.name.endswith('vector.control') for x in members):
    for member in members:
     if not member.isfile():continue
     parts=PurePosixPath(member.name).parts
     assert '..' not in parts and not PurePosixPath(member.name).is_absolute()
     if 'share' in parts:relative=parts[parts.index('share'):]
     elif 'lib' in parts:relative=parts[parts.index('lib'):]
     else:continue
     target=dest.joinpath(*relative);target.parent.mkdir(parents=True,exist_ok=True)
     source=tar.extractfile(member);assert source
     target.write_bytes(source.read());vector_count+=1
    found=True;break
 except (zlib.error,tarfile.TarError,EOFError):pass
 offset+=3
assert found,'Bundled pgvector archive not found'
version=subprocess.run([str(dest/'bin/postgres.exe'),'--version'],capture_output=True,text=True,check=True,creationflags=0x08000000).stdout.strip()
assert (dest/'lib/vector.dll').is_file(),'vector.dll missing'
assert (dest/'share/extension/vector.control').is_file(),'vector.control missing'
report={'source':asset['url'],'sha256':asset['digests']['sha256'],'package':'pg0-embedded==0.15.2','postgres':version,'postgres_files':count,'pgvector_files':vector_count,'vector_control':(dest/'share/extension/vector.control').read_text(),'note':'Native PostgreSQL binaries extracted only; no pg0 instance created.'}
(downloads/'postgresql-provenance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True))
