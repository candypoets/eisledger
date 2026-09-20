"""Prepare selected, already-released synthetic sources. Never open gold answers."""
import hashlib,json,subprocess,sys
from pathlib import Path
from scenarios import release_stage
out=Path(sys.argv[1]); name=sys.argv[2]
stages=[release_stage('retail',i) for i in (0,1)]
available={d['name']:d for s in stages for d in s['documents']}
def document(n):
 d=available[n]; text=subprocess.run(['pdftotext','-layout',d['path'],'-'],check=True,capture_output=True).stdout.decode()
 return dict(id='d_'+d['sha256'][:20],sourcePath=d['path'],sourceSha256=d['sha256'],text=text,textSha256=hashlib.sha256(text.encode()).hexdigest())
contexts=['company.pdf','counterparties.pdf','shop-register.pdf']
# Supporting sources are nominated by the experiment controller, not label answers.
contexts += sys.argv[3:]
out.mkdir(parents=True,exist_ok=False)
(out/'sources.json').write_text(json.dumps(dict(messageId='frozen-stage:'+stages[1]['manifest_sha256']+':'+stages[1]['stage_key'],documents=[document(name)],contextDocuments=[document(n) for n in contexts],request=dict(currentMessage=stages[1]['message'],receivedHistory=[s['message'] for s in stages])),indent=2))
