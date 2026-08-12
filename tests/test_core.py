"""원장·이자·생성기."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import generate, interest, schema  # noqa: E402


class TestSchema(unittest.TestCase):
    def 한바퀴(self, row, cls):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.csv"
            schema.write(path, [row], cls)
            return schema.read(path, cls)[0]

    def test_계좌를_한바퀴_돌려도_값이_안_변한다(self):
        row = schema.Account(
            "A1", "C1", "DP-101", date(2025, 1, 2), date(2026, 1, 2),
            Decimal("1000000"), 350, "SIMPLE", "ACT_365", "NORMAL",
            Decimal("1000000"), Decimal("35000"),
        )
        self.assertEqual(self.한바퀴(row, schema.Account), row)

    def test_금액이_Decimal로_돌아온다(self):
        row = schema.Account(
            "A1", "C1", "DP-101", date(2025, 1, 2), date(2026, 1, 2),
            Decimal("1000000"), 350, "SIMPLE", "ACT_365", "NORMAL",
            Decimal("1000000"), Decimal("35000"),
        )
        got = self.한바퀴(row, schema.Account)
        self.assertIsInstance(got.balance, Decimal)
        self.assertIsInstance(got.opened_on, date)
        self.assertIsInstance(got.rate_bp, int)

    def test_거래도_한바퀴_돈다(self):
        row = schema.Txn("T1", "A1", date(2025, 5, 5), Decimal("-30000"), "WITHDRAW")
        self.assertEqual(self.한바퀴(row, schema.Txn), row)


class TestInterest(unittest.TestCase):
    def test_단리는_원금_금리_일수의_곱이다(self):
        got = interest.gross_interest(
            Decimal("36500000"), 100, date(2025, 1, 1), date(2026, 1, 1),
            "SIMPLE", "ACT_365",
        )
        self.assertEqual(got, Decimal("365000"))  # 3,650만 × 1% × 365/365

    def test_복리가_단리보다_많다(self):
        args = (Decimal("10000000"), 500, date(2023, 1, 1), date(2026, 1, 1))
        단리 = interest.gross_interest(*args, "SIMPLE", "ACT_365")
        복리 = interest.gross_interest(*args, "COMPOUND", "ACT_365")
        self.assertGreater(복리, 단리)

    def test_윤년에만_일수기준이_갈린다(self):
        윤년 = date(2028, 3, 1)
        평년 = date(2027, 3, 1)
        self.assertNotEqual(
            interest.basis_days("ACT_365", 윤년), interest.basis_days("ACT_ACT", 윤년)
        )
        self.assertEqual(
            interest.basis_days("ACT_365", 평년), interest.basis_days("ACT_ACT", 평년)
        )

    def test_버림과_반올림이_다른_값을_준다(self):
        args = (Decimal("12345678"), 333, date(2025, 3, 7), date(2026, 1, 1),
                "SIMPLE", "ACT_365")
        self.assertNotEqual(
            interest.gross_interest(*args, rounding="FLOOR"),
            interest.gross_interest(*args, rounding="HALF_UP"),
        )

    def test_개설_전이면_이자가_0이다(self):
        got = interest.gross_interest(
            Decimal("1000000"), 350, date(2026, 5, 1), date(2026, 1, 1),
            "SIMPLE", "ACT_365",
        )
        self.assertEqual(got, Decimal(0))

    def test_모르는_계산방식은_거부한다(self):
        with self.assertRaises(ValueError):
            interest.gross_interest(
                Decimal("1000000"), 350, date(2025, 1, 1), date(2026, 1, 1),
                "MYSTERY", "ACT_365",
            )

    def test_비과세는_원천징수가_0이다(self):
        cfg = interest.load_tax()
        self.assertEqual(interest.withheld(Decimal("100000"), "EXEMPT", cfg), Decimal(0))
        self.assertGreater(interest.withheld(Decimal("100000"), "NORMAL", cfg), Decimal(0))


class TestGenerate(unittest.TestCase):
    def test_요청한_만큼_나온다(self):
        acc, _ = generate.build(500)
        self.assertEqual(len(acc), 500)

    def test_같은_시드면_같은_원장이_나온다(self):
        a1, t1 = generate.build(300, seed=7)
        a2, t2 = generate.build(300, seed=7)
        self.assertEqual(a1, a2)
        self.assertEqual(t1, t2)

    def test_다른_시드면_달라진다(self):
        a1, _ = generate.build(300, seed=7)
        a2, _ = generate.build(300, seed=8)
        self.assertNotEqual(a1, a2)

    def test_규모를_바꿔도_같은_코드로_돈다(self):
        for n in (100, 1_000, 5_000):
            with self.subTest(n=n):
                acc, _ = generate.build(n)
                self.assertEqual(len(acc), n)

    def test_잔액이_원금과_거래합계로_설명된다(self):
        """생성 직후에는 불변식이 성립한다. 깨지면 결함을 심은 것이다."""
        acc, txn = generate.build(500)
        moved = {}
        for t in txn:
            moved[t.account_id] = moved.get(t.account_id, Decimal(0)) + t.amount
        for a in acc:
            self.assertEqual(a.balance, a.principal + moved.get(a.account_id, Decimal(0)))

    def test_원장이_상품_마스터와_맞는다(self):
        products = interest.load_products()
        for a in generate.build(500)[0]:
            spec = products[a.product_code]
            self.assertEqual(a.interest_method, spec["interest_method"])
            self.assertEqual(a.day_basis, spec["day_basis"])

    def test_미수이자가_규칙과_맞는다(self):
        for a in generate.build(300)[0]:
            expected = interest.gross_interest(
                a.principal, a.rate_bp, a.opened_on, generate.AS_OF,
                a.interest_method, a.day_basis,
            )
            self.assertEqual(a.accrued_interest, expected)


if __name__ == "__main__":
    unittest.main()
