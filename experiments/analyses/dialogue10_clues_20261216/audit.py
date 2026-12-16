"""Verify both readers on all rule branches; prepare same-analysis, same-source writer comparisons."""
from pathlib import Path
from collections import Counter
import sys
from clues import (ClueSearch, CONTROL, ROOT, HERE, PREV, GRAPH, PIN, neo_reader,
                  check_files, digest, dumps, read, save)
from frozen import LocalNeo4j, ensure, load_inputs, hashes
from tools.kg_v3.import_anchor_snapshot import DATASET
from kg_pipeline.neo4j_anchor import ANCHOR_QUERY
from fresh_run import writer_payload
from check_rules import expected, hint

PRIVATE=HERE/'private'


def unchanged():
    info=read(PRIVATE/'preflight.json')
    pointer=ROOT/'knowledge/authored/semantic_grammar_20261107_separated_r1/latest.json'
    assert digest(pointer)==info['pointer_hash'] and digest(ROOT/read(pointer)['graph'])==digest(GRAPH)==PIN
    check_files(CONTROL,read(CONTROL/'artifact_hashes.json'))
    check_files(ROOT,read(CONTROL/'code_hashes.json'))
    assert len(load_inputs(CONTROL/'private/inputs.jsonl'))==10


def walk(db,search,text,units,seeds):
    receipts=[]
    def query(cypher,params):
        assert cypher==ANCHOR_QUERY and params['dataset_id']==DATASET
        assert params['seed_ids']==list(dict.fromkeys(s['node'] for hits in seeds.values() for s in hits))
        rows=db.query(cypher,params)
        receipts.append({'cypher':cypher,'parameters':params,'rows':rows})
        return rows
    trace=neo_reader(query,DATASET).open_walk(text,units,seeds)
    assert len(receipts)==1
    assert dumps(search.walk(text,units,seeds))==dumps(trace)
    return trace,receipts


def audit(db,search):
    values,paths,cards,rules=expected(read(GRAPH))
    assert len(rules)==59 and len(cards)==60
    # Form one deterministic test input per branch. Never feed a rule ID, the
    # expected expression or a reference sentence into any search or writer.
    items=[]; expected_keys=[]; starts={}; labels=[]; pos=0
    for index,((rid,bid),card) in enumerate(sorted(cards.items()),1):
        facts={k:choices[0] for k,choices in card['required'].items()}
        uid='probe'+str(index)
        token=str(index)
        unit={'id':uid,'kind':facts['unit_kind'],'span':[pos,pos+len(token)],'features':facts,'text':token}
        pos+=len(token)+1
        labels.append(token)
        items.append(unit)
        expected_keys.append((uid,rid,bid))
        starts[uid]=search.seeds(unit)
    text=' '.join(labels)
    old={u['id']:search.lexical.seeds(u) for u in items}
    summaries={}
    for mode,seeds in [('prior',old),('expanded',starts)]:
        trace,receipts=walk(db,search,text,items,seeds)
        delivered=dict(zip(map(tuple,trace['selected_ids']),trace['hints']))
        by_item={u['id']:u for u in items}
        keyset={k for k in expected_keys if k in delivered}
        assert len(delivered)==len(trace['hints'])==len(trace['selected_ids'])
        for (uid,rid,bid),actual in delivered.items():
            assert actual==hint(cards[rid,bid],by_item[uid])
        found_paths=set()
        for walk_row in trace['paths']:
            p=walk_row
            k=(p['start'],p['rule'],p['branch'],p['entry_path'][0]['edge'])
            assert paths[k]=={k:v for k,v in p.items() if k!='unit'}
            found_paths.add((p['unit'],p['rule'],p['branch']))
        assert set(delivered)==found_paths
        for key in expected_keys:
            uid,rid,bid=key
            rules[rid]['branches'][bid][mode]={
                'matched':key in keyset,'probe':uid,'starts':seeds[uid],
                'entry_nodes':[p['start'] for p in trace['paths']
                      if (p['unit'],p['rule'],p['branch'])==key]}
        summaries[mode]={'matched_rules':len({rid for _,rid,_ in keyset}),
                         'matched_branches':len(keyset),'probes':len(items),
                         'missing':[list(k) for k in expected_keys if k not in keyset]}
        save(PRIVATE/('audit_'+mode+'.json'),{'supplied':items,'seeds':seeds,'raw':receipts,'trace':trace})
    for item in rules.values():
        for mode in summaries:
            item[mode]=all(b[mode]['matched'] for b in item['branches'].values())
    save(PRIVATE/'rules.json',{'summary':summaries,'rules':rules,'kg':PIN})
    print('branch probes',summaries['prior']['matched_rules'],summaries['expanded'],flush=True)
    assert summaries['expanded']['matched_branches']==len(items)


def prepare():
    unchanged()
    db=LocalNeo4j()
    before=ensure(db,GRAPH,False)
    assert before==read(CONTROL/'neo4j_after.json')
    search=ClueSearch()
    if (PRIVATE/'prepared.json').exists(): raise FileExistsError('Study was already prepared')
    audit(db,search)
    result=[]
    for i,row in enumerate(load_inputs(CONTROL/'private/inputs.jsonl'),1):
        src=CONTROL/'private/records'/row['id']
        units=read(src/'analysis.json')
        seeds={}; sig={}
        for u in units:seeds[u['id']],sig[u['id']]=search.search(u)
        assert {k:d['prior'] for k,d in sig.items()}==read(src/'seeds.json')
        trace,receipts=walk(db,search,row['text'],units,seeds)
        old=read(src/'retrieval.json')
        old_by_key=dict(zip(map(tuple,old['selected_ids']),old['hints']))
        by_key=dict(zip(map(tuple,trace['selected_ids']),trace['hints']))
        assert all(by_key.get(k)==v for k,v in old_by_key.items())
        assert len(by_key)==len(trace['hints'])
        packet=writer_payload(row['text'],units,trace['hints'])
        prior=read(src/'writer_input.json')
        assert packet=={**prior,'knowledge':trace['hints']}
        assert read(src/'writer/wire.json')['messages'][1]['content']==dumps(prior)
        dest=PRIVATE/'prepared'/row['id']
        for filename,payload in [('input',row),('analysis',units),('clues',sig),('seeds',seeds),
                                 ('retrieval',trace),('query_receipts',receipts),('writer_input',packet)]:
            save(dest/(filename+'.json'),payload)
        additions=[{'key':list(k),'hint':v} for k,v in by_key.items() if k not in old_by_key]
        result.append({'n':i,'id':row['id'],'before':len(old_by_key),'after':len(by_key),'added':additions})
        print(i,len(old_by_key),'->',len(by_key),flush=True)
    after=ensure(db,GRAPH,False)
    assert before==after
    unchanged()
    save(PRIVATE/'prepared.json',{'control':CONTROL.name,'graph_sha256':PIN,
        'before':before,'after':after,'rows':result,'files':hashes(PRIVATE/'prepared'),
        'sources':{x.name:digest(x) for x in [HERE/'clues.py',Path(__file__),HERE/'PLAN.md']}})
    print('OK',sum(x['before'] for x in result),sum(x['after'] for x in result))

if __name__=='__main__':prepare()
