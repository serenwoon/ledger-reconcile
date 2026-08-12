"""결함 주입과 네 겹 대조.

앞의 세 갈래 시험은 **이 저장소의 주장을 붙드는 것**이다. 갈래 C가 양쪽에
똑같이 안 들어가면 「대조로는 원리적으로 못 잡는다」가 거짓이 되고, L4가
원천을 몰래 보고 있으면 「독립적으로 재계산한다」가 거짓이 된다.
"""

from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import defects, generate, matrix, recon  # noqa: E402

COUNT = 2_000


def build(only=None):
    acc, txn = generate.build(COUNT)
    return defects.apply(acc, txn, only=only)


def layers(findings) -> set:
    return {f.layer for f in findings}


class TestInjection(unittest.TestCase):
    def test_유형마다_심은_만큼_대장에_적힌다(self):
        *_, plan = build()
        self.assertEqual(len(plan.keys("D01_누락")), defects.INSTANCES)

    def test_상계는_격리하면_짝을_다_채운다(self):
        *_, plan = build(only="d05_offset")
        self.assertEqual(len(plan.keys("D05_상계")), defects.INSTANCES * 2)

    def test_누락이_지운_계좌에는_상계를_못_심는다(self):
        """결함끼리 간섭한다. 줄어드는 건 맞고, 남은 자리가 안 흔들리는 게 중요하다."""
        *_, 혼자 = build(only="d05_offset")
        *_, 같이 = build(only=["d01_missing", "d05_offset"])
        self.assertLessEqual(len(같이.keys("D05_상계")), len(혼자.keys("D05_상계")))
        self.assertTrue(같이.keys("D05_상계") <= 혼자.keys("D05_상계"))

    def test_격리하면_하나만_심는다(self):
        *_, plan = build(only="d07_code_mapping")
        self.assertEqual(plan.codes(), ["D07_코드매핑"])

    def test_결함_건수는_원장_규모를_안_따라간다(self):
        """규모가 커져도 결함 수가 그대로여야 상대 허용오차에 묻히는 걸 잴 수 있다."""
        counts = []
        for n in (1_000, 4_000):
            acc, txn = generate.build(n)
            *_, plan = defects.apply(acc, txn, only="d01_missing")
            counts.append(len(plan.keys("D01_누락")))
        self.assertEqual(counts[0], counts[1])

    def test_갈래_C는_원천과_대상에_똑같이_들어간다(self):
        """이게 깨지면 「대조로는 못 잡는다」가 거짓이 된다."""
        for name in ("c09_method", "c10_day_basis", "c11_invariant"):
            with self.subTest(name=name):
                s_acc, s_txn, t_acc, t_txn, _ = build(only=name)
                self.assertEqual(s_acc, t_acc)
                self.assertEqual(s_txn, t_txn)

    def test_갈래_C는_대조_세_겹을_전부_통과한다(self):
        for name in ("c09_method", "c10_day_basis", "c11_invariant"):
            with self.subTest(name=name):
                s_acc, s_txn, t_acc, t_txn, _ = build(only=name)
                found = recon.run(s_acc, s_txn, t_acc, t_txn, skip=("L4",))
                self.assertEqual(found, [])

    def test_갈래_A와_B는_원천을_안_건드린다(self):
        clean, txn = generate.build(COUNT)
        for fn in defects.TARGET_ONLY:
            with self.subTest(name=fn.__name__):
                s_acc, *_ = build(only=fn.__name__)
                self.assertEqual(s_acc, clean)


class TestLayers(unittest.TestCase):
    def test_누락은_건수_겹이_잡는다(self):
        self.assertIn("L1", layers(recon.run(*build(only="d01_missing")[:4])))

    def test_절사는_건수를_안_바꾸고_금액만_바꾼다(self):
        got = layers(recon.run(*build(only="d03_truncate")[:4]))
        self.assertNotIn("L1", got)
        self.assertIn("L2", got)

    def test_상계는_집계_두_겹을_통과한다(self):
        got = layers(recon.run(*build(only="d05_offset")[:4]))
        self.assertNotIn("L1", got)
        self.assertNotIn("L2", got)
        self.assertIn("L3", got)

    def test_뒤바뀜도_집계_두_겹을_통과한다(self):
        got = layers(recon.run(*build(only="d06_swap")[:4]))
        self.assertFalse({"L1", "L2"} & got)
        self.assertIn("L3", got)

    def test_L4는_원천을_보지_않는다(self):
        """원천을 통째로 비워도 결과가 같아야 독립적인 재계산이다."""
        s_acc, s_txn, t_acc, t_txn, _ = build(only="c09_method")
        본래 = recon.l4_recompute(s_acc, s_txn, t_acc, t_txn, recon.Tolerance())
        빈원천 = recon.l4_recompute([], [], t_acc, t_txn, recon.Tolerance())
        self.assertEqual(본래, 빈원천)
        self.assertTrue(본래)

    def test_깨끗한_원장에는_아무것도_안_울린다(self):
        acc, txn = generate.build(COUNT)
        self.assertEqual(recon.run(acc, txn, acc, txn), [])

    def test_모르는_상품코드를_L4가_짚는다(self):
        s_acc, s_txn, t_acc, t_txn, _ = build(only="n02_code_scheme")
        kinds = {f.kind for f in recon.l4_recompute(s_acc, s_txn, t_acc, t_txn, recon.Tolerance())}
        self.assertIn("모르는 상품", kinds)


class TestTolerance(unittest.TestCase):
    def test_허용오차를_올리면_총액_차이가_묻힌다(self):
        s_acc, s_txn, t_acc, t_txn, _ = build(only="d03_truncate")
        엄격 = recon.l2_totals(s_acc, s_txn, t_acc, t_txn, recon.Tolerance.named("엄격"))
        느슨 = recon.l2_totals(s_acc, s_txn, t_acc, t_txn, recon.Tolerance.named("상대 0.1%"))
        self.assertTrue(엄격)
        self.assertEqual(느슨, [])

    def test_격자에_적힌_이름을_전부_읽는다(self):
        for name in recon.Tolerance.grid():
            with self.subTest(name=name):
                self.assertIsInstance(recon.Tolerance.named(name), recon.Tolerance)

    def test_모르는_이름은_거부한다(self):
        with self.assertRaises(KeyError):
            recon.Tolerance.named("없는기준")

    def test_건별_허용오차는_총액과_따로_논다(self):
        tol = recon.Tolerance(row_abs=Decimal(5))
        self.assertTrue(tol.row_ok(Decimal(100), Decimal(103)))
        self.assertFalse(tol.total_ok(Decimal(100), Decimal(103)))


class TestMatrix(unittest.TestCase):
    def test_예측표에_열한_종이_다_있다(self):
        pred = matrix.load_predictions()["predictions"]
        *_, plan = build()
        결함 = [c for c in plan.codes() if not c.startswith("N")]
        self.assertEqual(sorted(pred), sorted(결함))

    def test_집계_겹은_합산에서_귀속되지_않는다(self):
        findings = [recon.Finding("L1", "-", "계좌 건수", "차 +1")]
        self.assertFalse(matrix._fired(findings, {"A1"}, attribute_aggregates=False)["L1"])
        self.assertTrue(matrix._fired(findings, {"A1"}, attribute_aggregates=True)["L1"])

    def test_처음_잡는_겹을_앞에서부터_고른다(self):
        self.assertEqual(matrix.first_layer({"L1": False, "L2": True, "L3": True, "L4": False}), "L2")
        self.assertEqual(matrix.first_layer({"L1": False, "L2": False, "L3": False, "L4": False}), "none")

    def test_격리_실측이_예측표와_맞는다(self):
        expect = {k: v["first"] for k, v in matrix.load_predictions()["predictions"].items()}
        got = matrix.isolated(COUNT)
        for code, row in got.items():
            if code.startswith("N"):
                continue
            with self.subTest(code=code):
                self.assertEqual(matrix.first_layer(row), expect[code])


if __name__ == "__main__":
    unittest.main()
