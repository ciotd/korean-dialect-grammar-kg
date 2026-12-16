"""Compare raw writer requests and replies, including the original order of candidates."""
import json
import sys
from collections import Counter
from pathlib import Path

from clues import CONTROL, HERE, ROOT, PIN, ClueSearch, read, save, dumps, digest, check_files
from frozen import load_inputs
from audit import PRIVATE, unchanged
from research_management.core import Registry


def verify(run):
    unchanged()
    check_files(run,read(run/'artifact_hashes.json'))
    check_files(ROOT,read(run/'code_hashes.json'))
    assert read(run/'neo4j_before.json')==read(run/'neo4j_after.json')==read(CONTROL/'neo4j_after.json')
    assert digest(run/'private/kg/graph.json')==PIN
    assert digest(run/'private/inputs.jsonl')==digest(CONTROL/'private/inputs.jsonl')
    repo=Registry(ROOT)
    check=repo.verify(run.name)
    assert check['status']=='passed' and repo.get(run.name)['integrity']['status']=='light_check_passed'
    engine=ClueSearch()
    output=read(run/'private/results.json')
    source=read(CONTROL/'private/results.json')
    inputs=load_inputs(CONTROL/'private/inputs.jsonl')
    assert len(inputs)==len(output)==len(source)==10
    cases=[];counts=Counter()
    rules=[set(),set()]
    for num,(row,old,new) in enumerate(zip(inputs,source,output),1):
        assert row['id']==old['id']==new['id'] and row['text']==old['input_text']==new['input_text']
        control=CONTROL/'private/records'/row['id']
        expanded=run/'private/records'/row['id']
        assert digest(control/'analysis.json')==digest(expanded/'analysis.json')
        entries=[]
        for idx,(folder,record) in enumerate([(control,old),(expanded,new)]):
            assert record['pipeline_completed'] and all(read(folder/'checks.json').values())
            path=folder/'writer'
            wire=read(path/'wire.json')
            meta=read(path/'meta.json')
            reply=read(path/'response.json')
            assert meta['http']==200 and reply['choices'][0]['finish_reason']=='stop' and not meta.get('reused_from_run')
            assert meta['usage']==reply['usage']
            packet=json.loads(wire['messages'][1]['content'])
            assert packet==read(folder/'writer_input.json')
            assert reply['choices'][0]['message']['content']==record['output_text']
            assert packet['text']==row['text']
            trace=read(folder/'retrieval.json')
            assert packet['knowledge']==trace['hints']
            units=read(folder/'analysis.json')
            reader=engine if idx else engine.lexical
            seeds={u['id']:reader.seeds(u) for u in units}
            assert seeds==read(folder/'seeds.json')
            assert dumps(engine.walk(row['text'],units,seeds))==dumps(trace)
            keys=list(map(tuple,trace['selected_ids']))
            assert len(set(keys))==len(keys)==len(packet['knowledge'])
            rules[idx].update(k[1] for k in keys)
            label=['old','new'][idx]
            counts[label+'_hints']+=len(keys)
            for key in ('prompt_tokens','completion_tokens','total_tokens'):counts[label+'_'+key]+=meta['usage'][key]
            counts[label+'_seconds']+=meta['seconds']
            if not idx:
                priorwire=wire;priorpacket=packet
            else:
                assert wire=={**priorwire,'messages':[priorwire['messages'][0],{'role':'user','content':dumps({**priorpacket,'knowledge':packet['knowledge']})}]}
                assert packet['analysis']==priorpacket['analysis']
            entries.append({'answer':record['output_text'],'ids':keys,'hints':packet['knowledge'],'usage':meta['usage']})
        a,b=entries
        old_map=dict(zip(a['ids'],a['hints']))
        new_map=dict(zip(b['ids'],b['hints']))
        assert all(new_map.get(k)==v for k,v in old_map.items())
        order=[k for k in b['ids'] if k in old_map]==a['ids']
        counts['old_order_changed']+=int(not order)
        counts['same_text']+=int(a['answer']==b['answer'])
        counts['same_packet']+=int(a['hints']==b['hints'])
        additions=[{'unit':k[0],'rule':k[1],'branch':k[2],**v} for k,v in new_map.items() if k not in old_map]
        cases.append({'n':num,'text':row['text'],'before':a,'after':b,'added':additions,'old_order_preserved':order})
    counts.update(old_rules=len(rules[0]),new_rules=len(rules[1]))
    data={'source':CONTROL.name,'run':run.name,'checked':check,'stats':dict(counts),'cases':cases,
          'unique_rules':[sorted(rr) for rr in rules],'human_scores':None}
    save(PRIVATE/'comparison.json',data)
    print('verified',check['checked_files'],dict(counts))

if __name__=='__main__':verify(Path(sys.argv[1]).resolve())

