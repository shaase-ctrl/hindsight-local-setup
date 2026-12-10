from pathlib import Path
import os,sys,shutil,json,subprocess
from huggingface_hub import snapshot_download
root=Path(r'__HINDSIGHT_ROOT__'); models=Path(r'__MODEL_ROOT__')
assert not str(root).startswith('__') and not str(models).startswith('__'),'Replace the placeholders first (guide P1)'
models.mkdir(parents=True,exist_ok=True)
for folder in [root/'runtime',root/'cache/service-profile',root/'cache/tmp']:folder.mkdir(parents=True,exist_ok=True)
runtime=root/'runtime/python312'
if not runtime.exists():shutil.copytree(sys.base_prefix,runtime)
subprocess.run(['icacls',str(models),'/grant','*S-1-5-19:(OI)(CI)M'],check=True,capture_output=True,creationflags=0x08000000)
os.environ['HF_HOME']=str(models/'huggingface')
items=[('BAAI/bge-m3','5617a9f61b028005a4858fdac845db406aefb181'),('BAAI/bge-reranker-v2-m3','953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e')]
manifest={}
for model,revision in items:
 print('DOWNLOADING',model,revision,flush=True)
 path=snapshot_download(repo_id=model,revision=revision,cache_dir=models/'huggingface/hub',allow_patterns=['*.json','pytorch_model.bin','model.safetensors','sentencepiece.bpe.model','tokenizer.model'],ignore_patterns=['onnx/*','imgs/*','assets/*'])
 manifest[model]={'revision':revision,'snapshot':path}
 (root/'config/models.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 print('READY',model,path,flush=True)
print('MODEL_MANIFEST',json.dumps(manifest),flush=True)
