"""규모 탐침.

여기 시험은 「숫자가 얼마인가」를 붙들지 않는다. 표본이 무작위라 값은 실행마다
조금씩 움직인다. 붙드는 건 **그 숫자가 무엇을 재는 것인가** 쪽이다.
"""

from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from probes import scale  # noqa: E402
from src import defects, generate  # noqa: E402


class TestBurial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = scale.burial([2_000, 20_000])

    def 골라내기(self, code, n):
        return next(r for r in self.rows if r["code"] == code and r["n"] == n)

    def test_집계가_보는_결함만_잰다(self):
        """총액을 안 바꾸는 결함은 허용오차와 무관하다. 넣으면 표가 거짓말을 한다."""
        codes = {r["code"] for r in self.rows}
        self.assertNotIn("D05_상계", codes)
        self.assertNotIn("D06_뒤바뀜", codes)

    def test_규모가_커지면_묻히는_임계가_내려간다(self):
        """결함 건수가 고정이므로 총액에서 차지하는 몫이 줄어든다."""
        작은 = self.골라내기("D01_누락", 2_000)["rel"]
        큰 = self.골라내기("D01_누락", 20_000)["rel"]
        self.assertLess(큰, 작은)

    def test_임계는_차이를_총액으로_나눈_값이다(self):
        r = self.골라내기("D03_절사", 2_000)
        self.assertEqual(r["rel"], r["gap"] / r["total"] * 100)

    def test_엄격에서는_아무것도_안_묻힌다(self):
        for r in self.rows:
            with self.subTest(code=r["code"], n=r["n"]):
                self.assertTrue(r["l2"]["엄격"])

    def test_누락은_건수_겹이_따로_운다(self):
        """L1은 허용오차를 안 쓴다. 이게 깨지면 두 축이 섞인 것이다."""
        self.assertTrue(self.골라내기("D01_누락", 2_000)["l1"])
        self.assertFalse(self.골라내기("D03_절사", 2_000)["l1"])

    def test_임계보다_느슨하면_묻히고_빡빡하면_잡힌다(self):
        for r in self.rows:
            for name, fired in r["l2"].items():
                if not name.startswith("상대"):
                    continue
                pct = Decimal(name.replace("상대", "").replace("%", "").strip())
                with self.subTest(code=r["code"], n=r["n"], tol=name):
                    self.assertEqual(fired, r["rel"] > pct)


class TestTiming(unittest.TestCase):
    def test_대조_행수를_같이_보고한다(self):
        acc, txn = generate.build(1_000)
        _, _, t_acc, t_txn, _ = defects.apply(acc, txn)
        row = scale.timing([1_000])[0]
        self.assertEqual(row["rows"], len(t_acc) + len(t_txn))

    def test_네_겹을_다_잰다(self):
        row = scale.timing([1_000])[0]
        for layer in ("L1", "L2", "L3", "L4"):
            self.assertIn(layer, row)

    def test_건별이_집계보다_오래_걸린다(self):
        row = scale.timing([5_000])[0]
        self.assertGreater(row["L3"], row["L1"] + row["L2"])


if __name__ == "__main__":
    unittest.main()
