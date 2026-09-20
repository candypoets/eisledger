"""Local text extraction fallback; source is never sent to an OCR provider."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]/'local-ocr/root'

def extract(path, out):
    path=Path(path).resolve();out=Path(out);out.mkdir(mode=0o700)
    source_hash=hashlib.sha256(path.read_bytes()).hexdigest()
    env={**os.environ,'LD_LIBRARY_PATH':str(ROOT/'usr/lib/x86_64-linux-gnu'),'TESSDATA_PREFIX':str(ROOT/'usr/share/tesseract-ocr/5/tessdata'),'OMP_THREAD_LIMIT':'1'}
    with tempfile.TemporaryDirectory(prefix='jev-ocr-') as temporary:
        prefix=Path(temporary)/'page'
        subprocess.run(['pdftoppm','-r','200','-png',str(path),str(prefix)],check=True,capture_output=True,timeout=120)
        pages=sorted(Path(temporary).glob('page-*.png'))
        if not pages:raise ValueError('No rendered pages')
        texts=[]
        for index,page in enumerate(pages):
            result=subprocess.run([str(ROOT/'usr/bin/tesseract'),str(page),'stdout','-l','eng+fra+deu+ltz'],check=True,capture_output=True,env=env,timeout=120)
            text=result.stdout.decode('utf-8');(out/f'page-{index+1:04d}.txt').write_text(text);texts.append(text)
        text='\n\f\n'.join(texts)
    result={'text':text,'textSha256':hashlib.sha256(text.encode()).hexdigest(),'sourceSha256':source_hash,'pages':len(texts),'extraction':'local Tesseract 5.3.0 eng+fra+deu+ltz; full PDF at 200 dpi'}
    (out/'extraction.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':print(json.dumps(extract(*sys.argv[1:3])))
