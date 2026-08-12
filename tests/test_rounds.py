"""차수 — 쌓고 견주기.

여기 시험 둘이 3단계의 주장을 붙든다. 결함을 하나 빼도 남은 결함이 **같은
계좌에** 그대로 있어야 차수 비교가 의미를 갖는다. 그게 깨지면 전부 「신규」로
잡혀 비교가 통째로 무의미해진다.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import defects, generate, recon, rounds  # noqa: E402

COUNT = 2_000


class TestPickStability(unittest.TestCase):
    def 심은자리(self, names, code):
        acc, txn = generate.build(COUNT)
        *_, plan = defects.apply(acc, txn, only=names)
        return plan.keys(code)

    def test_다른_결함을_빼도_같은_계좌에_심는다(self):
        """🔴 이게 깨지면 차수 비교가 전부 「신규」로 나온다.

        누락이 지운 계좌에는 못 심으므로 줄어들 수는 있다. 줄어드는 건
        괜찮고 **남은 자리가 옮겨 다니면** 안 된다.
        """
        혼자 = self.심은자리(["d05_offset"], "D05_상계")
        같이 = self.심은자리(["d01_missing", "d05_offset", "c11_invariant"], "D05_상계")
        self.assertTrue(같이 <= 혼자, f"자리가 옮겨갔다: {같이 - 혼자}")

    def test_짝은_지워진_계좌가_낀_것만_빠진다(self):
        """거른 뒤 짝을 지으면 하나가 빠질 때 뒤가 전부 밀린다."""
        혼자 = self.심은자리(["d05_offset"], "D05_상계")
        같이 = self.심은자리(["d01_missing", "d05_offset"], "D05_상계")
        self.assertEqual(len(혼자 - 같이) % 2, 0)  # 짝 단위로만 빠진다

    def test_앞선_결함이_행을_지워도_뒤가_안_밀린다(self):
        """누락이 20건을 지우면 뒤 결함이 보는 목록 길이가 달라진다."""
        누락없이 = self.심은자리(["d07_code_mapping"], "D07_코드매핑")
        누락과함께 = self.심은자리(["d01_missing", "d07_code_mapping"], "D07_코드매핑")
        self.assertEqual(누락없이 - 누락과함께, set())

    def test_거래도_같은_거래에_심는다(self):
        혼자 = self.심은자리(["d04_sign_flip"], "D04_부호반전")
        같이 = self.심은자리(["d01_missing", "d02_duplicate", "d04_sign_flip"], "D04_부호반전")
        self.assertEqual(혼자, 같이)

    def test_기준시점_거래번호가_계좌를_따라간다(self):
        """순번으로 매기면 차수마다 다른 거래가 된다."""
        acc, txn = generate.build(COUNT)
        _, _, _, t_txn, plan = defects.apply(acc, txn, only=["n03_cutoff"])
        late = {t.txn_id for t in t_txn if t.txn_id.startswith("TLATE")}
        self.assertEqual(late, {f"TLATE{k}" for k in plan.keys("N03_기준시점")})


class TestCompare(unittest.TestCase):
    def 스냅(self, number, findings):
        return {"round": number, "findings": [
            {"layer": l, "key": k, "kind": c, "detail": ""} for l, k, c in findings
        ]}

    def test_첫_차수는_전부_신규다(self):
        got = rounds.compare([self.스냅(1, [("L3", "A1", "balance")])])
        self.assertEqual((got[0]["신규"], got[0]["잔존"]), (1, 0))

    def test_그대로_있으면_잔존이다(self):
        f = [("L3", "A1", "balance")]
        got = rounds.compare([self.스냅(1, f), self.스냅(2, f)])
        self.assertEqual((got[1]["잔존"], got[1]["신규"], got[1]["해소"]), (1, 0, 0))

    def test_사라지면_해소다(self):
        got = rounds.compare([self.스냅(1, [("L3", "A1", "balance")]), self.스냅(2, [])])
        self.assertEqual(got[1]["해소"], 1)

    def test_사라졌다_다시_나오면_재발이다(self):
        f = [("L3", "A1", "balance")]
        got = rounds.compare([self.스냅(1, f), self.스냅(2, []), self.스냅(3, f)])
        self.assertEqual(got[2]["재발"], 1)
        self.assertEqual(got[2]["신규"], 0)
        self.assertEqual(got[2]["재발목록"], ["L3|A1|balance"])

    def test_재발은_두_차수로는_안_보인다(self):
        f = [("L3", "A1", "balance")]
        got = rounds.compare([self.스냅(1, f), self.스냅(2, f)])
        self.assertEqual(got[1]["재발"], 0)

    def test_값이_바뀌어도_같은_지적이다(self):
        a = {"round": 1, "findings": [{"layer": "L3", "key": "A1", "kind": "balance", "detail": "1 → 2"}]}
        b = {"round": 2, "findings": [{"layer": "L3", "key": "A1", "kind": "balance", "detail": "9 → 8"}]}
        self.assertEqual(rounds.compare([a, b])[1]["잔존"], 1)

    def test_집계_겹의_신규는_가림해제로_따로_센다(self):
        got = rounds.compare([self.스냅(1, []), self.스냅(2, [("L1", "-", "계좌 건수")])])
        self.assertEqual(got[1]["가림해제"], ["L1|-|계좌 건수"])

    def test_첫_차수는_가림해제가_아니다(self):
        got = rounds.compare([self.스냅(1, [("L1", "-", "계좌 건수")])])
        self.assertEqual(got[0]["가림해제"], [])


class TestRunAndReport(unittest.TestCase):
    def test_차수를_돌리면_파일이_남는다(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = rounds.run(1, COUNT, out=Path(tmp))
            self.assertTrue((Path(tmp) / "round_01.json").exists())
            self.assertEqual(snap["round"], 1)
            self.assertTrue(snap["injected"])

    def test_차수가_갈수록_심는_결함이_준다(self):
        self.assertGreater(len(rounds.SCENARIO[1]), len(rounds.SCENARIO[2]))
        self.assertGreater(len(rounds.SCENARIO[2]), len(rounds.SCENARIO[3]))

    def test_시나리오에_되살아나는_결함이_있다(self):
        살아남 = set(rounds.SCENARIO[1]) - set(rounds.SCENARIO[2])
        self.assertTrue(살아남 & set(rounds.SCENARIO[3]))

    def test_차수가_없으면_안내를_준다(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("차수가 없다", rounds.report(Path(tmp)))

    def test_쌓아서_견주면_재발이_보고된다(self):
        with tempfile.TemporaryDirectory() as tmp:
            for r in (1, 2, 3):
                rounds.run(r, COUNT, out=Path(tmp))
            text = rounds.report(Path(tmp))
            self.assertIn("재발", text)
            self.assertEqual(len(rounds.load(Path(tmp))), 3)

    def test_지적은_대조기가_낸_것_그대로다(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = rounds.run(3, COUNT, out=Path(tmp))
            acc, txn = generate.build(COUNT)
            s_acc, s_txn, t_acc, t_txn, _ = defects.apply(acc, txn, only=rounds.SCENARIO[3])
            self.assertEqual(len(snap["findings"]), len(recon.run(s_acc, s_txn, t_acc, t_txn)))


if __name__ == "__main__":
    unittest.main()
