"""계약 — 이 판이 계약을 지키는가.

여기 시험은 **파일에서 읽어서** 돌린다. 생성기를 다시 돌려 견주면 생성기가
바뀌었을 때 계약도 같이 따라 움직여서 아무것도 안 붙든다. 파일이 계약이므로
파일을 읽어야 한다.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal, getcontext
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import contract, interest, recon, schema  # noqa: E402


class TestContractHolds(unittest.TestCase):
    def test_이_판이_계약을_지킨다(self):
        problems = contract.verify()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_계약_파일이_전부_있다(self):
        for name in ("source_accounts.csv", "source_txns.csv",
                     "target_accounts.csv", "target_txns.csv",
                     "expected.json", "README.md"):
            with self.subTest(name=name):
                self.assertTrue((contract.CONTRACT / name).exists(), name)

    def test_원장을_읽으면_기대한_만큼_나온다(self):
        want = contract.load()
        acc = schema.read(contract.CONTRACT / "source_accounts.csv", schema.Account)
        self.assertEqual(len(acc), want["params"]["count"])

    def test_지적이_하나도_안_비었다(self):
        want = contract.load()
        self.assertTrue(want["findings"])
        self.assertTrue(want["arithmetic"])

    def test_네_겹이_다_발화한다(self):
        """한 겹이라도 조용하면 계약이 그 겹을 안 붙들고 있는 것이다."""
        layers = {k.split("|")[0] for k in contract.load()["findings"]}
        self.assertEqual(layers, {"L1", "L2", "L3", "L4"})

    def test_집계도_계약이다(self):
        want = contract.load()
        s_acc = schema.read(contract.CONTRACT / "source_accounts.csv", schema.Account)
        self.assertEqual(str(sum(a.balance for a in s_acc)), want["totals"]["source"]["잔액"])


class TestDivisionPrecision(unittest.TestCase):
    """🔴 두 판이 갈리는 자리. 이 시험이 그 규칙을 붙든다."""

    def test_기본_문맥이_28자리_HALF_EVEN이다(self):
        self.assertEqual(getcontext().prec, 28)
        self.assertEqual(getcontext().rounding, "ROUND_HALF_EVEN")

    def test_복리_금리는_정밀도에_따라_값이_다르다(self):
        """나눠서 곱하면 반올림이 상쇄돼 되돌아온다. 몫 자체를 봐야 한다."""
        from decimal import localcontext
        낮게 = Decimal(350) / 10000 / 12
        with localcontext() as ctx:
            ctx.prec = 50
            높게 = Decimal(350) / 10000 / 12
        self.assertNotEqual(낮게, 높게)

    def test_계약에_복리_표본이_들어_있다(self):
        methods = {r["interest_method"] for r in contract.load()["arithmetic"]}
        self.assertIn("COMPOUND", methods)

    def test_윤년과_평년이_짝으로_들어_있다(self):
        """분모가 갈리는 자리라 한쪽만 있으면 규칙을 못 붙든다."""
        rows = [r for r in contract.load()["arithmetic"] if r["day_basis"] == "ACT_ACT"]
        values = {r["gross_interest"] for r in rows}
        self.assertGreater(len(values), 1)

    def test_정밀도를_낮추면_최종_이자가_갈린다(self):
        """실측 — 28·20·12자리는 같은 값을 주고 8자리에서 2원 어긋난다.

        그러니까 34자리를 쓰는 구현도 이 표본에서는 같은 답을 낼 공산이 크다.
        계약이 28자리를 못 박는 건 **어긋나기 때문이 아니라 물어볼 필요를
        없애기 위해서**다. 여덟 건에서 같았다는 건 어디서나 같다는 뜻이 아니다.
        """
        args = (Decimal("87654321"), 420, date(2024, 2, 29), date(2026, 6, 30),
                "COMPOUND", "ACT_ACT")
        기준 = interest.gross_interest(*args)
        getcontext().prec = 8
        try:
            낮게 = interest.gross_interest(*args)
        finally:
            getcontext().prec = 28
        self.assertNotEqual(기준, 낮게)

    def test_정밀도가_아주_낮으면_셈이_터진다(self):
        """조용히 틀린 값을 주는 것보다는 낫다. 다만 자바는 예외 종류가 다르다."""
        from decimal import InvalidOperation
        args = (Decimal("87654321"), 420, date(2024, 2, 29), date(2026, 6, 30),
                "COMPOUND", "ACT_ACT")
        getcontext().prec = 6
        try:
            with self.assertRaises(InvalidOperation):
                interest.gross_interest(*args)
        finally:
            getcontext().prec = 28


class TestRegeneration(unittest.TestCase):
    def test_다시_만들면_같은_것이_나온다(self):
        """시드가 고정이라 build를 두 번 돌려도 같아야 한다."""
        with tempfile.TemporaryDirectory() as tmp:
            a = contract.write(Path(tmp))
            b = contract.write(Path(tmp))
            self.assertEqual(a["findings"], b["findings"])
            self.assertEqual(a["totals"], b["totals"])

    def test_다시_만든_것이_저장된_것과_같다(self):
        """🔴 계약 파일이 손으로 고쳐졌거나 코드가 바뀌면 여기서 걸린다."""
        with tempfile.TemporaryDirectory() as tmp:
            fresh = contract.write(Path(tmp))
            stored = contract.load()
            self.assertEqual(fresh["findings"], stored["findings"])
            self.assertEqual(fresh["arithmetic"], stored["arithmetic"])
            self.assertEqual(fresh["totals"], stored["totals"])

    def test_기대_파일이_읽히는_JSON이다(self):
        raw = (contract.CONTRACT / "expected.json").read_text(encoding="utf-8")
        self.assertIn("_division", json.loads(raw))
        self.assertEqual(raw.count("\r"), 0)  # LF


if __name__ == "__main__":
    unittest.main()
