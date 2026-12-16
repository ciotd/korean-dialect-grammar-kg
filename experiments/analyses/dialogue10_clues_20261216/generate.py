"""Re-use the ten approved analyses and send each expanded knowledge packet once."""
import shutil
import time
from pathlib import Path
from clues import CONTROL, HERE, GRAPH, ROOT, PIN, digest, read, save, check_files, dumps
from audit import PRIVATE, unchanged
from frozen import (SEED, EXTRAS, LocalNeo4j, ensure, freeze, hashes, new_run, register_run, session, load_inputs)
from evaluate import AnalysisClient
from fresh_run import PROMPTS, check_delivery

def run():
    unchanged()
    prep=read(PRIVATE/'prepared.json')
    audit=read(PRIVATE/'rules.json')
    assert prep['control']==CONTROL.name and prep['graph_sha256']==PIN
    assert audit['summary']['expanded']['matched_rules']==59 and not audit['summary']['expanded']['missing']
    check_files(PRIVATE/'prepared',prep['files'])
    check_files(HERE,prep['sources'])
    db=LocalNeo4j()
    assert ensure(db,GRAPH,False)==prep['before']==prep['after']
    sdk=session()
    client=AnalysisClient(sdk,short=False)
    data=CONTROL/'private/inputs.jsonl'
    inputs=load_inputs(data)
    out=new_run('dialogue10_bm25_clues')
    graph=freeze(out,data,len(inputs),'neo4j')
    for root,files in [(HERE, ['PLAN.md','audit.py','clues.py','generate.py']),
                       (HERE.parent/'dialogue10_input_20261216',['readers.py','check_rules.py']),
                       (HERE.parent/'dialogue10_compact_20261216',['evaluate.py','frozen.py','compact.py','explicit.py'])]:
        for name in files:
            f=root/name
            target=out/'code_snapshot'/f.relative_to(ROOT)
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(f,target)
    save(out/'code_hashes.json',hashes(out/'code_snapshot'))
    config=read(out/'config.json')
    config.update(program_id='dialogue10_bm25_clues',parent=CONTROL.name,analysis_reused=True,
        model_calls_planned_per_input=1,thinking=EXTRAS['off'],database_prepared=True,
        query_receipts_origin='Pre-generation live read-only Neo4j with new starts. No cached writer outputs.',
        audit_sha256=digest(PRIVATE/'rules.json'),preparation_sha256=digest(PRIVATE/'prepared.json'),
        research_question='Does adding grammatical cues to lexical BM25 preserve offers and reach missing knowledge? Compare new outputs under the same recorded analyses.',
        stop='One fresh writer call for each frozen input. No response replacement. Developer sample, no external evaluation.')
    save(out/'config.json',config)
    save(out/'neo4j_before.json',prep['before'])
    records=[]
    for index,row in enumerate(inputs,1):
        src=CONTROL/'private/records'/row['id']
        folder=out/'private/records'/row['id']
        shutil.copytree(PRIVATE/'prepared'/row['id'],folder)
        assert read(folder/'input.json')==row
        assert digest(folder/'analysis.json')==digest(src/'analysis.json')
        packet=read(folder/'writer_input.json')
        trace=read(folder/'retrieval.json')
        before=read(src/'writer/wire.json')
        assert before['messages'][0]=={'role':'system','content':PROMPTS['writer']}
        assert before['messages'][1]['content']==dumps({**packet,'knowledge':read(src/'writer_input.json')['knowledge']})
        assert packet['knowledge']==trace['hints']
        assert before['chat_template_kwargs']==EXTRAS['off']['chat_template_kwargs']
        record={'id':row['id'],'input_text':row['text'],'output_text':None,'pipeline_completed':False,
             'variant':'expanded_bm25','provider':'qwen','analysis_parent':CONTROL.name,'db_reads':1,
             'human_evaluation':None, 'hints':len(trace['hints']),'paths':len(trace['paths'])}
        prev=client.calls
        tick=time.perf_counter()
        stage='writer'
        try:
            reply=client.call('writer',PROMPTS['writer'],packet,None,folder/'writer',2048,SEED)
            stage='wire_check'
            expected={**before,'messages':[before['messages'][0],{'role':'user','content':dumps(packet)}]}
            assert read(folder/'writer/wire.json')==expected
            check_delivery(packet,trace,read(folder/'seeds.json'),read(folder/'query_receipts.json'),'neo4j',folder,reply)
            record.update(status='generated_requires_human_review',output_text=reply['output_text'],pipeline_completed=True)
        except Exception as error:
            record.update(status='failed',error_type=type(error).__name__,stage=stage,error=str(error)[:200])
            save(folder/'failure.json',{'stage':stage,'type':type(error).__name__,'detail':str(error)[:200]})
        record.update(api_attempts=client.calls-prev,wall_seconds=round(time.perf_counter()-tick,3))
        save(folder/'result.json',record)
        records.append(record)
        print(index,record['status'],record.get('error_type',''),record['wall_seconds'],flush=True)
    save(out/'private/results.json',records)
    complete=sum(r['pipeline_completed'] for r in records)
    save(out/'metrics.json',{'records':len(records),'unattempted_records':len(inputs)-len(records),
        'valid_output_records':complete,'scope_calls':0,'api_attempts':client.calls,'db_reads':len(records),
        'changed_records':sum(r['pipeline_completed'] and r['output_text']!=r['input_text'] for r in records),
        'independent_quality':None})
    if complete<len(inputs):
        save(out/'interruption.json',{'complete':complete,'expected':len(inputs)})
    try:
        save(out/'neo4j_after.json',ensure(db,graph,False))
        assert read(out/'neo4j_after.json')==prep['before']
        check_files(ROOT,read(out/'code_hashes.json'))
        unchanged()
    except Exception as err:
        save(out/'failure.json',{'type':type(err).__name__,'detail':str(err)[:200]})
    save(out/'artifact_hashes.json',hashes(out))
    register_run(ROOT,out)
    print('complete',complete,'attempts',client.calls)
if __name__=='__main__':run()
