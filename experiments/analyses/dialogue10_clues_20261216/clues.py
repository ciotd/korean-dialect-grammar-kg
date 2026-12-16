"""Add grammar evidence to the existing lexical BM25 starts. No change to the graph."""
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'dialogue10_input_20261216'
sys.path.insert(0, str(PREV))
from readers import frozen, python_reader, neo_reader
from frozen import BASE, ROOT, PIN, digest, read, save, dumps, check_files
from lexical import BM25
from kg_pipeline.anchor_search import spelling, SPECIAL

CONTROL = ROOT / 'experiments/runs/20261216T021510372780Z_dialogue10_input_only'
GRAPH = CONTROL / 'private/kg/graph.json'


def term(key, value):
    return f'{key}={spelling(value)}'


def priority(field, value):
    # Only a search preference, never permission to apply a rule.
    if field in ('question_kind', 'auxiliary_kind', 'voice') or (field,value)==('prefinal_type','gess'):
        return 2
    if field in ('speech_act', 'semantic_function') or (field,value)==('polarity','negative'):
        return 1
    return 0


class ClueSearch:
    """Keep lexical starts. Add at most one distinct grammar clue per span/unit.

    BM25 scores condition bundles from the KG. Only positive evidence is scored.
    The returned entry IDs are FeatureValue nodes, not preselected rule IDs.
    """
    def __init__(self, graph=GRAPH):
        if digest(graph)!=PIN:
            raise ValueError('Unexpected graph version')
        self.lexical = python_reader(graph)
        self.nodes = defaultdict(list)
        self.branches = defaultdict(set)
        self.terms = {}
        indices=[]
        for node in self.lexical.reader.graph['nodes']:
            if node['type']!='FeatureValue':continue
            field,raw = (node['properties'][key] for key in ('feature','value'))
            val=spelling(raw)
            if val in SPECIAL or not priority(field,val):continue
            key=term(field,val)
            for _,rid,bid in self.lexical.routes(node['id']):
                if node['id'] not in self.nodes[key]:
                    self.nodes[key].append(node['id'])
                self.branches[key].add(bid)
        for rid,rule in sorted(self.lexical.reader.rules.items()):
            for b in rule['branches']:
                tokens=sorted({term(k,v) for k,vals in b['conditions'].items() for v in vals
                               if spelling(v) not in SPECIAL})
                self.terms[b['id']]=set(tokens)
                indices.append({'id':b['id'],'branches':[{'id':b['id'],'tokens':tokens}]})
        self.ranker=BM25(indices)

    def search(self,unit):
        lexical=self.lexical.seeds(unit)
        raw=dict(unit.get('observed') or {})
        raw.update({k:v for k,v in unit['features'].items() if v not in (None,'','unknown')})
        raw.setdefault('unit_kind',unit['kind'])
        features={k:spelling(v) for k,v in raw.items() if isinstance(v,str) and spelling(v) not in SPECIAL}
        # Typed index terms prevent e.g. tense=present from matching subject_honorific=present.
        query={'id':unit['id'],'span':unit['span'],'text':'','features':features,'relations':{},'morphs':[]}
        scored={hit['doc']:hit for hit in self.ranker.search('',[query])}
        ranked=[]
        for k,val in sorted(features.items()):
            label=term(k,val)
            if label not in self.nodes:continue
            matches=[scored[b] for b in sorted(self.branches[label]) if b in scored and label in scored[b]['shared']]
            if not matches:continue
            top=max(matches,key=lambda h:h['score'])
            ranked.append({'field':k,'word':val,'nodes':sorted(self.nodes[label]),'priority':priority(k,val),
                           'score':round(top['score'],6),'terms':top['shared']})
        ranked.sort(key=lambda v:(-v['priority'],-v['score'],v['field'],v['word']))
        starts=list(lexical)
        if ranked:
            chosen=ranked[0]
            for node in chosen['nodes']:
                if node not in {v['node'] for v in starts}:
                    starts.append({'node':node,**{k:chosen[k] for k in ('field','word','score','terms')}})
        return starts, {'prior':lexical,'positive_signals':ranked,'new_starts':starts[len(lexical):]}

    def seeds(self,unit):
        return self.search(unit)[0]

    def walk(self,text,units,seeds):
        # Python cross-check follows the raw incoming edges; its old docs index only lexical IDs.
        import copy
        engine=copy.copy(self.lexical)
        engine.docs=dict(self.lexical.docs)
        for values in seeds.values():
            for hit in values:
                nid=hit['node']
                if nid not in engine.docs:
                    if not list(engine.routes(nid)):
                        raise ValueError('Unconnected starting node')
                    engine.docs[nid]={'field':hit['field'],'word':hit['word']}
        return engine.open_walk(text,units,seeds)
