"""규모 — 결함이 언제 총액에 묻히는가, 건별 대조는 얼마나 비싸지는가.

1단계에서 안 나온 숫자가 이 둘뿐이다.

결함 인스턴스 수는 원장 규모를 안 따라간다. 잘못된 매핑 규칙 하나는 특정
상품에만 걸리고 잘못 돈 배치는 그날 것에만 걸린다. 그래서 원장이 커질수록
같은 결함이 총액에서 차지하는 몫이 줄고, 어느 지점부터 상대 허용오차 안으로
들어간다. **결함은 그대로인데 안 잡히기 시작하는 지점**이 있다는 뜻이다.

    python -m probes.scale --sizes 10000,50000,100000
"""

from __future__ import annotations

import argparse
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import defects, generate, recon  # noqa: E402
from src import cli  # noqa: E402

# 집계 겹이 볼 수 있는 결함만. 나머지는 총액을 안 바꾸므로 허용오차와 무관하다.
AGGREGATE_VISIBLE = ["d01_missing", "d02_duplicate", "d03_truncate", "d04_sign_flip"]


def _sums(acc, txn) -> dict:
    return {
        "잔액": sum(a.balance for a in acc),
        "미수이자": sum(a.accrued_interest for a in acc),
        "거래액": sum(t.amount for t in txn),
    }


def burial(sizes: list) -> list:
    """규모별로 **묻히는 데 필요한 상대 허용오차**를 잰다.

    격자에 잡히느냐 마느냐로만 보면 격자를 어떻게 잡았느냐에 답이 끌려간다.
    결함이 총액에서 차지하는 몫 자체를 재면 격자와 무관한 값이 나오고,
    그게 규모에 따라 어떻게 움직이는지가 이 절의 질문이다.

    L1은 여기서 빼둔다. 건수 대조는 허용오차를 안 쓰므로 섞으면 「허용오차와
    무관한 것」이 「허용오차가 잡았다」로 읽힌다.
    """
    grid = recon.Tolerance.grid()
    rows = []
    for n in sizes:
        base_acc, base_txn = generate.build(n)
        for name in AGGREGATE_VISIBLE:
            s_acc, s_txn, t_acc, t_txn, plan = defects.apply(base_acc, base_txn, only=name)
            code = plan.codes()[0]
            before, after = _sums(s_acc, s_txn), _sums(t_acc, t_txn)

            # 세 합계 중 결함이 가장 크게 드러나는 쪽. 그게 이 결함의 실질 신호다.
            best, gap, total = None, Decimal(0), Decimal(1)
            for label in before:
                d = abs(after[label] - before[label])
                base = abs(before[label]) or Decimal(1)
                if best is None or d / base > gap / total:
                    best, gap, total = label, d, base

            l1 = bool(recon.l1_counts(s_acc, s_txn, t_acc, t_txn, recon.Tolerance()))
            l2 = {
                g: bool(recon.l2_totals(s_acc, s_txn, t_acc, t_txn, recon.Tolerance.named(g)))
                for g in grid
            }
            rows.append({
                "n": n, "code": code, "where": best, "gap": gap, "total": total,
                "rel": gap / total * 100, "l1": l1, "l2": l2,
            })
        del base_acc, base_txn
    return rows


def timing(sizes: list) -> list:
    """겹마다 얼마나 걸리는가. 실무가 집계에서 멈추는 이유가 비용이라면."""
    tol = recon.Tolerance()
    rows = []
    for n in sizes:
        base_acc, base_txn = generate.build(n)
        s_acc, s_txn, t_acc, t_txn, _ = defects.apply(base_acc, base_txn)
        row = {"n": n, "rows": len(t_acc) + len(t_txn)}
        for label, fn in recon.LAYERS:
            t0 = time.perf_counter()
            fn(s_acc, s_txn, t_acc, t_txn, tol)
            row[label] = time.perf_counter() - t0
        rows.append(row)
        del base_acc, base_txn, s_acc, s_txn, t_acc, t_txn
    return rows


def report(sizes: list) -> str:
    grid = recon.Tolerance.grid()
    rows = burial(sizes)
    times = timing(sizes)

    lines = ["# 규모 — 묻히는 지점과 대조 비용", "",
             "## 묻히는 데 필요한 상대 허용오차", "",
             "결함이 총액에서 차지하는 몫이다. **이 값보다 느슨한 상대 허용오차를 걸면 "
             "결함이 그대로 있는데 금액 겹이 조용해진다.** 결함 건수는 규모를 안 따라가므로 "
             "원장이 커지면 이 값이 내려간다 — 같은 결함이 점점 묻기 쉬워진다는 뜻이다.", "",
             "「L1」은 건수 겹이 따로 울리는지다. 건수 대조는 허용오차를 안 쓰므로 "
             "이 표와 무관하게 잡는다.", "",
             "| 계좌 | 결함 | 드러나는 합계 | 차이 | **묻히는 임계** | L1 |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| {r['n']:,} | {r['code']} | {r['where']} | {r['gap']:,} "
            f"| **{r['rel']:.7f}%** | {'울림' if r['l1'] else '조용'} |"
        )

    lines += ["", "### 격자에 대보면", "",
              "| 계좌 | 결함 | " + " | ".join(grid) + " |",
              "|---|---|" + "---|" * len(grid)]
    for r in rows:
        marks = " | ".join("잡음" if r["l2"][g] else "**묻힘**" for g in grid)
        lines.append(f"| {r['n']:,} | {r['code']} | {marks} |")

    lines += ["", "## 겹별 소요 시간 (초)", "",
              "| 계좌 | 대조 행 | L1 | L2 | L3 | L4 | 집계 대비 건별 |",
              "|---|---|---|---|---|---|---|"]
    for t in times:
        agg = t["L1"] + t["L2"]
        deep = t["L3"] + t["L4"]
        ratio = f"{deep / agg:.0f}배" if agg > 0 else "—"
        lines.append(
            f"| {t['n']:,} | {t['rows']:,} | {t['L1']:.4f} | {t['L2']:.4f} "
            f"| {t['L3']:.3f} | {t['L4']:.3f} | {ratio} |"
        )
    return "\n".join(lines)


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="규모를 올려가며 잰다")
    ap.add_argument("--sizes", default="10000,50000,100000")
    ap.add_argument("--out")
    args = ap.parse_args()

    sizes = [int(x) for x in args.sizes.split(",")]
    text = report(sizes)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
