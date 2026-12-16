"""Regression checks with no API calls and no changes to the graph."""
import unittest
from copy import deepcopy
from clues import ClueSearch, CONTROL, read, HERE
from frozen import load_inputs

class ClueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine=ClueSearch()
        cls.rows=load_inputs(CONTROL/'private/inputs.jsonl')
        cls.units=[read(CONTROL/'private/records'/r['id']/'analysis.json') for r in cls.rows]

    def test_no_lost_seeds_even_under_conflict(self):
        for units in self.units:
            for u in units:
                before=self.engine.lexical.seeds(u)
                for value in (None,'unknown','polar','wh'):
                    v=deepcopy(u)
                    v['features'].update(question_kind=value,subject_honorific='present',addressee_level='formal')
                    after=self.engine.seeds(v)
                    self.assertEqual(before,after[:len(before)])

    def test_no_guess_from_common_context_alone(self):
        for f in ({},{'question_kind':'unknown','ending_tag':'EF','tense':'past','predicate_class':'verb','addressee_level':'plain'}):
            unit={'id':'unit','span':[0,1],'kind':'predicate','text':'가','features':f,'observed':{}}
            self.assertEqual(self.engine.seeds(unit),[])

    def test_question_clue_not_sentence_or_id(self):
        unit={'id':'any','span':[0,1],'kind':'predicate','text':'뭐','observed':{},'features':{}}
        for q,form in [('wh','-노'),('polar','-나')]:
            unit['features']={'question_kind':q}
            seeds=self.engine.seeds(unit)
            self.assertEqual({x['node'] for x in seeds},set(self.engine.nodes['question_kind='+q]))
            self.assertIn(form,[f for h in self.engine.walk('뭐',[unit],{'any':seeds})['hints'] for f in h['candidate_forms']])
            self.assertEqual({s['field'] for s in seeds},{'question_kind'})

    def test_direct_audit_and_one_entry_per_branch(self):
        info=read(HERE/'private/rules.json')
        self.assertEqual(info['summary']['expanded']['matched_branches'],60)
        self.assertEqual(len(info['rules']),59)
        for r in info['rules'].values():
            self.assertTrue(all(b['expanded']['entry_nodes'] for b in r['branches'].values()))
        self.assertEqual(sum(r['prior'] for r in info['rules'].values()),50)

    def test_recompute_all_starts(self):
        for row,units in zip(self.rows,self.units):
            d=HERE/'private/prepared'/row['id']
            self.assertEqual(read(d/'seeds.json'),{u['id']:self.engine.seeds(u) for u in units})
            prior=read(CONTROL/'private/records'/row['id']/'retrieval.json')
            new=read(d/'retrieval.json')
            self.assertTrue(set(map(tuple,prior['selected_ids'])).issubset(set(map(tuple,new['selected_ids']))))
            self.assertEqual(new['budget_omitted'],[])

if __name__=='__main__':unittest.main(verbosity=2)

