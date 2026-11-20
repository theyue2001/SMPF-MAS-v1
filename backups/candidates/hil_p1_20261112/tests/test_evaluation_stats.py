"""Phase 4 evaluation statistics: literal expected values computed by hand."""
import unittest

from smpf_mas.evaluation import stats
from smpf_mas.evaluation.stats import MetricUndefined


class TestRankCorrelation(unittest.TestCase):
    def test_average_ranks_ties(self):
        self.assertEqual(stats.average_ranks([10, 20, 20, 30]), [1.0, 2.5, 2.5, 4.0])

    def test_spearman_without_ties(self):
        # d = [-1, 1, -1, 1, 0], sum d^2 = 4, rho = 1 - 6*4 / (5*24) = 0.8
        self.assertAlmostEqual(stats.spearman_rho([1, 2, 3, 4, 5], [2, 1, 4, 3, 5]), 0.8, places=12)
        # x=[1,2,3,4], y=[2,1,4,3]: sum d^2 = 4, rho = 1 - 24/60 = 0.6
        self.assertAlmostEqual(stats.spearman_rho([1, 2, 3, 4], [2, 1, 4, 3]), 0.6, places=12)

    def test_spearman_with_ties_uses_mid_ranks(self):
        # ranks x = [1, 2.5, 2.5, 4], y = [1, 3, 2, 4]; deviations from 2.5:
        # dx = [-1.5, 0, 0, 1.5], dy = [-1.5, .5, -.5, 1.5]; sxy = 4.5, sxx = 4.5, syy = 5
        # rho = 4.5 / sqrt(4.5 * 5) = sqrt(0.9)
        self.assertAlmostEqual(stats.spearman_rho([1, 2, 2, 3], [1, 3, 2, 4]), 0.9486832980505138, places=12)

    def test_kendall_tau_b(self):
        # x=[1,2,3,4], y=[2,1,4,3]: concordant 4, discordant 2, no ties -> 2/6
        self.assertAlmostEqual(stats.kendall_tau_b([1, 2, 3, 4], [2, 1, 4, 3]), 1 / 3, places=12)

    def test_kendall_tau_b_with_ties(self):
        # x=[1,2,2,3], y=[1,3,2,4]: nc=5, nd=0, n0=6, pairs tied in x n1=1, in y n2=0
        # tau_b = 5 / sqrt((6-1)(6-0)) = 5 / sqrt(30)
        self.assertAlmostEqual(stats.kendall_tau_b([1, 2, 2, 3], [1, 3, 2, 4]), 0.9128709291752769, places=12)
        # x=[1,1,2,2], y=[1,2,1,2]: nc=1, nd=1, n1=2, n2=2 -> 0 / sqrt(4*4) = 0
        self.assertAlmostEqual(stats.kendall_tau_b([1, 1, 2, 2], [1, 2, 1, 2]), 0.0, places=12)
        # x=[1,1,2], y=[1,1,3]: pair (0,1) tied in both; nc=2, nd=0, n1=n2=1 -> 2/sqrt(2*2) = 1
        self.assertAlmostEqual(stats.kendall_tau_b([1, 1, 2], [1, 1, 3]), 1.0, places=12)

    def test_undefined_cases_raise(self):
        with self.assertRaises(MetricUndefined):
            stats.kendall_tau_b([1, 1, 1], [1, 2, 3])
        with self.assertRaises(MetricUndefined):
            stats.spearman_rho([2, 2, 2], [1, 2, 3])
        with self.assertRaises(MetricUndefined):
            stats.spearman_rho([1], [1])
        with self.assertRaises(ValueError):
            stats.spearman_rho([1, None], [1, 2])
        res = stats.safe(stats.kendall_tau_b, [1, 1], [1, 2])
        self.assertEqual((res["value"], res["status"]), (None, "undefined"))


class TestKappa(unittest.TestCase):
    def test_two_categories(self):
        # po = 6/8; pa = pb = (5/8, 3/8); pe = 25/64 + 9/64 = 34/64; kappa = (48/64-34/64)/(30/64) = 7/15
        a = ["x", "x", "y", "y", "x", "y", "x", "x"]
        b = ["x", "y", "y", "y", "x", "x", "x", "x"]
        self.assertAlmostEqual(stats.cohen_kappa(a, b), 7 / 15, places=12)

    def test_three_categories(self):
        # po = 4/6; pa = (2,2,2)/6, pb = (2,3,1)/6; pe = (4+6+2)/36 = 1/3; kappa = (2/3-1/3)/(2/3) = 0.5
        self.assertAlmostEqual(stats.cohen_kappa([1, 1, 2, 2, 3, 3], [1, 2, 2, 2, 3, 1]), 0.5, places=12)

    def test_single_shared_category_is_undefined(self):
        with self.assertRaises(MetricUndefined):
            stats.cohen_kappa(["a", "a"], ["a", "a"])


class TestICC(unittest.TestCase):
    # Shrout & Fleiss (1979) 6 targets x 4 judges. Sums of squares (x24): SST 4055, SSR 1349, SSC 2339,
    # SSE 367 -> MSR 1349/120, MSC 2339/72, MSE 367/360.
    SF = [[9, 2, 5, 8], [6, 1, 3, 2], [8, 4, 6, 8], [7, 1, 2, 6], [10, 5, 6, 9], [6, 2, 4, 7]]

    def test_shrout_fleiss_icc_3_1(self):
        # (MSR-MSE)/(MSR+3MSE) = (3680/360)/(5148/360) = 920/1287
        self.assertAlmostEqual(stats.icc_3_1(self.SF), 920 / 1287, places=12)

    def test_shrout_fleiss_icc_2_1(self):
        # (MSR-MSE)/(MSR+3MSE+4(MSC-MSE)/6) = 3680/(4047+1101+7552) = 3680/12700 = 184/635
        self.assertAlmostEqual(stats.icc_2_1(self.SF), 184 / 635, places=12)

    def test_constant_rater_offset(self):
        # [[1,2],[3,4],[5,6]]: MSR = 8, MSC = 1.5, MSE = 0 -> ICC(3,1) = 1, ICC(2,1) = 8/(8 + 2*1.5/3) = 8/9
        m = [[1, 2], [3, 4], [5, 6]]
        self.assertAlmostEqual(stats.icc_3_1(m), 1.0, places=12)
        self.assertAlmostEqual(stats.icc_2_1(m), 8 / 9, places=12)

    def test_icc_rejects_missing_and_small(self):
        with self.assertRaises(ValueError):
            stats.icc_2_1([[1, None], [2, 3]])
        with self.assertRaises(MetricUndefined):
            stats.icc_3_1([[1, 2]])


class TestTopK(unittest.TestCase):
    def test_overlap(self):
        a, b = ["D1", "D2", "D3", "D4"], ["D2", "D5", "D1", "D3"]
        self.assertEqual(stats.top_k_overlap(a[:2], b[:2], 2), 0.5)
        self.assertAlmostEqual(stats.top_k_overlap(a[:3], b[:3], 3), 2 / 3, places=12)

    def test_k_is_required_and_checked(self):
        with self.assertRaises(TypeError):
            stats.top_k_overlap(["D1"], ["D1"])  # no default k
        with self.assertRaises(ValueError):
            stats.top_k_overlap([], [], 0)
        with self.assertRaises(MetricUndefined):
            stats.top_k_overlap(["D1", "D2", "D3"], ["D1", "D2"], 2)


if __name__ == "__main__":
    unittest.main()
