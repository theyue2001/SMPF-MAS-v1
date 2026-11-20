import unittest
from smpf_scoring import qfd_importance,minmax_qfd,soc_weighted,integrate,select_final_order

class TestSMPF04(unittest.TestCase):
    def test_minmax(self):self.assertEqual(minmax_qfd({'a':10,'b':20}),{'a':0.,'b':1.})
    def test_maxonly_prohibited(self):self.assertNotEqual(minmax_qfd({'a':10,'b':20})['a'],10/20)
    def test_all_equal_stop(self):
        with self.assertRaises(ValueError):minmax_qfd({'a':10,'b':10})
    def test_missing_not_zero(self):
        with self.assertRaises(ValueError):minmax_qfd({'a':None,'b':5})
    def test_relation_five_levels(self):
        self.assertEqual(qfd_importance({'n':5},['r'],{('n','r'):9})['r'],45)
        with self.assertRaises(ValueError):qfd_importance({'n':5},['r'],{('n','r'):8})
    def test_missing_relation_not_zero(self):
        with self.assertRaises(ValueError):qfd_importance({'n':4},['r'],{})
    def test_soc_scale(self):
        self.assertAlmostEqual(soc_weighted({'r':{'comprehensibility':7,'manageability':1,'meaningfulness':4}}, {'comprehensibility':1/3,'manageability':1/3,'meaningfulness':1/3})['r'],0.5)
    def test_all_three_rankings_and_no_automatic_final(self):
        rows=integrate({'r1':1.0,'r2':0.6},{'r1':0.1,'r2':0.9},{'alpha':0.5,'beta':0.5})
        by={r['requirement_id']:r for r in rows}
        self.assertAlmostEqual(by['r2']['step13_weighted_additive_score'],0.75)
        self.assertAlmostEqual(by['r2']['step12_multiplicative_joint_strength'],0.54)
        self.assertEqual(by['r1']['qfd_only_rank'],1)
        self.assertEqual(by['r2']['multiplicative_rank'],1)
        self.assertEqual(by['r2']['weighted_additive_rank'],1)
        self.assertTrue(all('final_method' not in r for r in rows))
    def test_method_needs_human_approval(self):
        rows=integrate({'a':0.6,'b':1.0},{'a':0.9,'b':0.1},{'alpha':0.5,'beta':0.5})
        with self.assertRaises(ValueError):select_final_order(rows,'multiplicative_step12',{})
        human={'decision_id':'D1','approved_by_role':'design_team','reason':'joint support','method_version':'0.7'}
        self.assertEqual(select_final_order(rows,'multiplicative_step12',human)[0]['requirement_id'],'a')
    def test_ties_share_rank(self):
        rows=integrate({'a':0.5,'b':0.5,'c':1},{'a':0.5,'b':0.5,'c':0.5},{'alpha':0.5,'beta':0.5})
        by={r['requirement_id']:r for r in rows}
        self.assertEqual(by['a']['weighted_additive_rank'],by['b']['weighted_additive_rank'])
    def test_explicit_weights(self):
        with self.assertRaises(ValueError):integrate({'r':0.5},{'r':0.5},{'alpha':0.7,'beta':0.4})
if __name__=='__main__':unittest.main()
