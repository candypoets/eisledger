"""Bounded source preparation projection, no classifications or calculations."""
import json


def prepare_sources(job,snapshot,limit=20,after=0):
    manifest=json.loads((job/'document-extraction.json').read_text())['attachments']
    sources=[];remaining=16000
    for index,source in enumerate(manifest[after:after+limit],after+1):
        texts=[(key,item) for key,item in snapshot['texts'].items() if
               (item['source_path'],item['source_sha256'])==(source['source_path'],source['sha256'])]
        texts.sort(key=lambda row:row[1]['channel']!='embedded')
        channels=[]
        for key,item in texts[:1]:
            lines=[]
            for number,line in enumerate(item['lines'][:40],1):
                value=line[:360]
                used=len(value.encode())
                if used>remaining:break
                remaining-=used;lines.append({'line':number,'text':value,'truncated':value!=line})
            channels.append({'text':key,'channel':item['channel'],'page':item['page'],
                'lines':lines,'line_count':len(item['lines']),'has_more':len(lines)<len(item['lines']),
                'next_first':len(lines)+1,'other_channels':len(texts)-1})
        sources.append({'source_id':index,'source_path':source['source_path'],'sha256':source['sha256'],
            'status':source['status'],'warnings':source.get('warnings',[]),'page_count':source.get('page_count'),
            'text_channels':channels,'visual_review':'Operator reviews originals; text projection is not visual review'})
    value=json.loads((job/'job.json').read_text())
    message=value.get('message',{});body=message.get('text',message.get('body',''))
    return {'current_request':{'message_id':message.get('message_id'),'text':body[:8000],
                'truncated':len(body)>8000,'full_request':'/run/job/job.json'},
            'trusted_preparation_context':value.get('preparation_context'),
            'source_texts':sources,'source_texts_has_more':len(manifest)>after+limit,
            'source_selection':'Exact inspect --source TEXT --first NEXT_FIRST --limit COUNT; add --tokens only for needed token handles. Source hash and warnings retained; other channels/original pages remain available.'}
