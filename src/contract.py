"""계약 — 어떤 구현이든 이 답을 그대로 내야 한다.

이 저장소에는 판이 둘이다. 파이썬과 자바. 둘이 **같은 원장을 읽고 같은 지적을
내야** 서로를 검사할 수 있고, 그러려면 말이 아니라 파일로 못 박아야 한다.

계약은 세 겹이다.

**탐지** — 어떤 지적이 나와야 하는가. 신원은 ``layer|key|kind``다. ``detail``은
계약이 아니다. 자리표시와 천 단위 구분은 표시 방식이지 판정이 아니고, 그것까지
맞추라고 하면 구현이 서로의 서식을 베끼게 된다.

**산술** — 이자가 정확히 얼마인가. 탐지만 고정하면 **이자를 틀리게 셈해도
계약을 통과한다.** 값이 틀려도 「다르다」는 사실은 그대로라 지적은 똑같이
나오기 때문이다. 그래서 계산 결과를 따로 못 박는다.

**집계** — 세 합계가 양쪽에서 얼마인가.

## 🔴 나눗셈 정밀도

여기서 두 판이 갈린다. ``rate_bp / 10000``은 나누어떨어지지만 복리의
``rate / 12``는 안 떨어진다. 350bp면 ``0.0029166...``가 끝없이 이어진다.

파이썬 ``Decimal``은 기본 문맥이 **유효숫자 28자리 · ROUND_HALF_EVEN**이라
알아서 자른다. 자바 ``BigDecimal``은 **정밀도를 안 주면 예외를 던진다**.
``MathContext.DECIMAL128``은 34자리라 여기와 다르다.

→ **어떤 구현이든 나눗셈은 유효숫자 28자리 · HALF_EVEN으로 한다.**
마지막에 원 단위로 떨어뜨릴 때만 버림(``ROUND_DOWN``)이다.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from . import cli, defects, generate, interest, recon, schema

CONTRACT = Path(__file__).resolve().parent.parent / "fixtures" / "contract"

# 눈으로 훑을 수 있는 크기로 줄인다. 유형당 세 건이면 열넷이 다 나오고
# 사람이 CSV를 열어 확인할 수 있다.
COUNT = 60
INSTANCES = 3
SEED = 20260812
TOLERANCE = "엄격"

# 산술을 못 박을 표본. 갈릴 만한 자리를 일부러 고른다 —
# 나누어떨어지지 않는 나눗셈 · 복리 거듭제곱 · 윤년 분모.
ARITHMETIC = [
    # (원금, 금리bp, 개설일, 기준일, 방식, 일수기준)
    ("1000000", 350, "2026-03-22", "2026-06-30", "SIMPLE", "ACT_365"),
    ("1000000", 350, "2024-03-22", "2024-06-30", "SIMPLE", "ACT_ACT"),  # 윤년
    ("1000000", 350, "2025-03-22", "2025-06-30", "SIMPLE", "ACT_ACT"),  # 평년
    ("12345678", 333, "2023-01-15", "2026-06-30", "SIMPLE", "ACT_365"),
    ("1000000", 350, "2023-06-30", "2026-06-30", "COMPOUND", "ACT_365"),  # rate/12 무한소수
    ("87654321", 420, "2024-02-29", "2026-06-30", "COMPOUND", "ACT_ACT"),
    ("100000", 275, "2026-06-29", "2026-06-30", "SIMPLE", "ACT_365"),  # 하루
    ("100000", 275, "2026-06-30", "2026-06-30", "SIMPLE", "ACT_365"),  # 0일 → 0
]


def _identity(f: recon.Finding) -> str:
    return f"{f.layer}|{f.key}|{f.kind}"


def _sums(acc, txn) -> dict:
    """집계 겹. ``build``와 ``verify``가 같은 것을 써야 한다.

    한쪽에만 있으면 계약을 쓰는 셈법과 재는 셈법이 갈릴 수 있고, 갈려도
    양쪽이 사이좋게 틀린 채로 통과한다.
    """
    return {
        "잔액": str(sum(a.balance for a in acc)),
        "미수이자": str(sum(a.accrued_interest for a in acc)),
        "거래액": str(sum(t.amount for t in txn)),
    }


def build() -> dict:
    """계약 원장과 기대 결과를 만든다."""
    was = defects.INSTANCES
    defects.INSTANCES = INSTANCES
    try:
        base_acc, base_txn = generate.build(COUNT, seed=SEED)
        s_acc, s_txn, t_acc, t_txn, plan = defects.apply(base_acc, base_txn, seed=SEED)
        findings = recon.run(s_acc, s_txn, t_acc, t_txn, recon.Tolerance.named(TOLERANCE))
    finally:
        defects.INSTANCES = was

    arithmetic = []
    for principal, rate_bp, opened, as_of, method, basis in ARITHMETIC:
        from datetime import date
        got = interest.gross_interest(
            Decimal(principal), rate_bp, date.fromisoformat(opened),
            date.fromisoformat(as_of), method, basis,
        )
        arithmetic.append({
            "principal": principal, "rate_bp": rate_bp,
            "opened_on": opened, "as_of": as_of,
            "interest_method": method, "day_basis": basis,
            "gross_interest": str(got),
        })

    return {
        "_note": "어떤 구현이든 이 답을 그대로 내야 한다. 자세한 규칙은 fixtures/contract/README.md.",
        "_division": "모든 나눗셈은 유효숫자 28자리 · HALF_EVEN. 원 단위로 떨어뜨릴 때만 버림.",
        "params": {"count": COUNT, "instances": INSTANCES, "seed": SEED,
                   "as_of": generate.AS_OF.isoformat(), "tolerance": TOLERANCE},
        "arithmetic": arithmetic,
        "totals": {"source": _sums(s_acc, s_txn), "target": _sums(t_acc, t_txn)},
        "injected": {code: sorted(plan.keys(code)) for code in plan.codes()},
        "findings": sorted(_identity(f) for f in findings),
    }, (s_acc, s_txn, t_acc, t_txn)


def write(out: Path = CONTRACT) -> dict:
    doc, (s_acc, s_txn, t_acc, t_txn) = build()
    out.mkdir(parents=True, exist_ok=True)
    schema.write(out / "source_accounts.csv", s_acc, schema.Account)
    schema.write(out / "source_txns.csv", s_txn, schema.Txn)
    schema.write(out / "target_accounts.csv", t_acc, schema.Account)
    schema.write(out / "target_txns.csv", t_txn, schema.Txn)
    (out / "expected.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return doc


def load(out: Path = CONTRACT) -> dict:
    return json.loads((out / "expected.json").read_text(encoding="utf-8"))


def verify(out: Path = CONTRACT) -> list:
    """계약 원장을 **파일에서 읽어** 돌리고 기대 결과와 견준다.

    생성기를 다시 돌리지 않는다. 파일이 계약이므로 파일을 읽어야 한다.
    """
    want = load(out)
    s_acc = schema.read(out / "source_accounts.csv", schema.Account)
    s_txn = schema.read(out / "source_txns.csv", schema.Txn)
    t_acc = schema.read(out / "target_accounts.csv", schema.Account)
    t_txn = schema.read(out / "target_txns.csv", schema.Txn)

    got = sorted(_identity(f) for f in recon.run(
        s_acc, s_txn, t_acc, t_txn, recon.Tolerance.named(want["params"]["tolerance"])
    ))

    problems = []
    for k in set(want["findings"]) - set(got):
        problems.append(f"기대했는데 안 나옴: {k}")
    for k in set(got) - set(want["findings"]):
        problems.append(f"기대에 없는데 나옴: {k}")

    from datetime import date
    for row in want["arithmetic"]:
        got_i = interest.gross_interest(
            Decimal(row["principal"]), row["rate_bp"],
            date.fromisoformat(row["opened_on"]), date.fromisoformat(row["as_of"]),
            row["interest_method"], row["day_basis"],
        )
        if str(got_i) != row["gross_interest"]:
            problems.append(
                f"이자 어긋남: {row['principal']}·{row['rate_bp']}bp·{row['interest_method']}"
                f" 기대 {row['gross_interest']} · 실측 {got_i}"
            )

    for side, acc, txn in (("source", s_acc, s_txn), ("target", t_acc, t_txn)):
        got_sums = _sums(acc, txn)
        for label, want_value in want["totals"][side].items():
            if got_sums[label] != want_value:
                problems.append(
                    f"합계 어긋남: {side} {label} 기대 {want_value} · 실측 {got_sums[label]}"
                )
    return problems


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="계약 픽스처")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="🔴 계약을 새로 쓴다. 양쪽 판이 다 바뀌어야 한다")
    b.add_argument("--dir", default=str(CONTRACT))
    v = sub.add_parser("verify", help="이 판이 계약을 지키는지 본다")
    v.add_argument("--dir", default=str(CONTRACT))
    args = ap.parse_args()

    if args.cmd == "build":
        doc = write(Path(args.dir))
        print(f"계좌 {doc['params']['count']} · 지적 {len(doc['findings'])}건 "
              f"· 산술 {len(doc['arithmetic'])}건 → {args.dir}")
    else:
        problems = verify(Path(args.dir))
        for p in problems:
            print("  🔴", p)
        print(f"계약 위반 {len(problems)}건" if problems else "계약을 지킨다")
        raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
