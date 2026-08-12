"""결함 유형 × 검출 겹 행렬 — 이 저장소의 결과물.

두 가지를 나란히 낸다.

**격리** — 결함을 하나씩만 심고 돌린다. 어느 겹이 그 결함을 처음 잡는지
말할 수 있는 유일한 방법이다.

**합산** — 열넷을 한꺼번에 심고 돌린다. 격리에서 잡히던 게 합산에서 사라지면
그건 결함끼리 서로를 가린 것이다. 두 칸의 차이가 곧 발견이다.

예측표(`fixtures/predictions.json`)는 대조기를 쓰기 전에 박아뒀다. 여기서
하는 일은 그 예측과 실측을 맞춰보는 것이다.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import cli, defects, generate, recon

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
LAYER_ORDER = ["L1", "L2", "L3", "L4"]


def load_predictions(path=None) -> dict:
    return json.loads((path or FIXTURES / "predictions.json").read_text(encoding="utf-8"))


def _fired(findings, keys, attribute_aggregates: bool) -> dict:
    """겹마다 이 결함을 잡았는지.

    🔴 집계 겹(L1·L2)은 **격리 실행에서만** 귀속시킬 수 있다. 심은 결함이
    하나뿐이면 집계가 울린 원인도 하나다. 합산 실행에서는 열넷이 같은 종을
    울리므로 누가 울렸는지 못 가린다 — 그때 집계 겹은 "무언가 틀렸다"까지만
    말하고 **무엇이 틀렸는지는 말하지 않는다.**
    """
    out = {}
    for layer in LAYER_ORDER:
        rows = [f for f in findings if f.layer == layer]
        if layer in ("L1", "L2"):
            out[layer] = bool(rows) if attribute_aggregates else False
        else:
            out[layer] = any(f.key in keys for f in rows)
    return out


def isolated(count: int, tol_name: str = "엄격") -> dict:
    """결함 하나씩 격리해서 돌린다."""
    base_acc, base_txn = generate.build(count)
    tol = recon.Tolerance.named(tol_name)
    out = {}

    for fn in defects.ALL_INJECTORS:
        s_acc, s_txn, t_acc, t_txn, plan = defects.apply(base_acc, base_txn, only=fn.__name__)
        code = plan.codes()[0]
        findings = recon.run(s_acc, s_txn, t_acc, t_txn, tol)
        out[code] = _fired(findings, plan.keys(code), attribute_aggregates=True)
    return out


def combined(count: int, tol_name: str = "엄격") -> tuple:
    """열넷을 한꺼번에 심고 돌린다. 집계 겹의 전체 판정을 따로 돌려준다."""
    base_acc, base_txn = generate.build(count)
    tol = recon.Tolerance.named(tol_name)
    s_acc, s_txn, t_acc, t_txn, plan = defects.apply(base_acc, base_txn)
    findings = recon.run(s_acc, s_txn, t_acc, t_txn, tol)

    # 🔴 겹치는 키는 귀속에서 뺀다. 유형당 20건씩 열넷을 심으면 같은 계좌가
    # 두 결함에 함께 걸리는 일이 실제로 생긴다. 그걸 그대로 세면 잡지도 않은
    # 결함을 잡은 것으로 계산한다 — 남의 결함이 울린 종을 제 것으로 치는 셈.
    codes = plan.codes()
    unique = {
        code: plan.keys(code) - set().union(*(plan.keys(c) for c in codes if c != code))
        for code in codes
    }
    per_defect = {
        code: _fired(findings, unique[code], attribute_aggregates=False) for code in codes
    }
    shared = {code: len(plan.keys(code)) - len(unique[code]) for code in codes}
    aggregate = [f for f in findings if f.layer in ("L1", "L2")]
    counts = (len(s_acc), len(t_acc), len(s_txn), len(t_txn))
    return per_defect, aggregate, counts, shared


def first_layer(row: dict) -> str:
    for layer in LAYER_ORDER:
        if row.get(layer):
            return layer
    return "none"


def report(count: int, tol_name: str = "엄격") -> str:
    iso = isolated(count, tol_name)
    comb, aggregate, counts, shared = combined(count, tol_name)
    expect = {k: v["first"] for k, v in load_predictions()["predictions"].items()}
    s_acc, t_acc, s_txn, t_txn = counts

    lines = [
        f"# 결함 유형 × 검출 겹  (계좌 {count:,}건 · 허용오차 「{tol_name}」)",
        "",
        "## 격리 — 결함을 하나씩만 심었을 때",
        "",
        "| 결함 | 예측 | 실측 | L1 | L2 | L3 | L4 | 예측대로 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    hit = miss = 0
    for code in sorted(c for c in iso if not c.startswith("N")):
        row = iso[code]
        got, want = first_layer(row), expect.get(code, "?")
        ok = got == want
        hit, miss = hit + ok, miss + (not ok)
        marks = " | ".join("●" if row[x] else "·" for x in LAYER_ORDER)
        lines.append(f"| {code} | {want} | **{got}** | {marks} | {'✅' if ok else '🔴'} |")

    lines += [
        "",
        f"예측 적중 **{hit}/{hit + miss}**",
        "",
        "## 합산 — 열넷을 한꺼번에 심었을 때",
        "",
        "🔴 집계 겹은 여기서 귀속이 안 된다. 열넷이 같은 종을 울리므로 "
        "**「무언가 틀렸다」까지만 말하고 무엇이 틀렸는지는 말하지 않는다.** "
        "귀속되는 건 키를 짚는 L3·L4뿐이다.",
        "",
        "「겹친 키」는 다른 결함에도 함께 걸린 계좌다. 귀속에서 뺐다 — "
        "세면 남의 결함이 울린 종을 제 것으로 친다.",
        "",
        "| 결함 | 격리 | 합산(L3·L4만) | 겹친 키 |",
        "|---|---|---|---|",
    ]
    for code in sorted(c for c in iso if not c.startswith("N")):
        lines.append(
            f"| {code} | {first_layer(iso[code])} | {first_layer(comb.get(code, {}))} "
            f"| {shared.get(code, 0)} |"
        )

    lines += ["", "### 합산 실행의 집계 겹 판정", "",
              f"- 계좌 원천 {s_acc:,} · 대상 {t_acc:,}", f"- 거래 원천 {s_txn:,} · 대상 {t_txn:,}", ""]
    lines += [f"- **{f.layer} {f.kind}** — {f.detail}" for f in aggregate] or ["- 아무것도 안 울렸다"]

    lines += ["", "## 오탐 — 정상 차이를 결함이라 부른 겹", "",
              "| 정상 차이 | 격리 | 합산(L3·L4만) |", "|---|---|---|"]
    for code in sorted(c for c in iso if c.startswith("N")):
        lines.append(f"| {code} | {first_layer(iso[code])} | {first_layer(comb.get(code, {}))} |")

    return "\n".join(lines)


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="검출 행렬을 뽑는다")
    ap.add_argument("--count", type=int, default=10_000)
    ap.add_argument("--tolerance", default="엄격", choices=recon.Tolerance.grid())
    ap.add_argument("--out")
    args = ap.parse_args()

    text = report(args.count, args.tolerance)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
