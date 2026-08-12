"""돌연변이 — 겹을 하나씩 죽여보고 무엇을 잃는지 본다.

겹을 빼도 검출이 그대로면 그 겹은 검출력이 0이다. 있어도 되는 이유가
따로 있을 수는 있지만(싸다·빠르다) **잡아서 있는 게 아니라는 건 알고
있어야 한다.**

앞 프로젝트에서 규칙 하나를 네 번 고치는 동안 매번 「시험이 규칙을
붙드는가」만 묻고 「그 규칙이 옳은가」는 한 번도 안 물었다. 그때는 다 만든
뒤 최종 검토가 잡았다. 이번엔 처음부터 둔다.

    python -m probes.mutation --count 10000
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import defects, generate, matrix, recon  # noqa: E402
from src import cli  # noqa: E402

LAYERS = ["L1", "L2", "L3", "L4"]


def sweep(count: int, tol_name: str = "엄격") -> dict:
    base_acc, base_txn = generate.build(count)
    tol = recon.Tolerance.named(tol_name)

    out = {}
    for skip in [()] + [(layer,) for layer in LAYERS]:
        caught = {}
        for fn in defects.ALL_INJECTORS:
            s_acc, s_txn, t_acc, t_txn, plan = defects.apply(
                base_acc, base_txn, only=fn.__name__
            )
            code = plan.codes()[0]
            findings = recon.run(s_acc, s_txn, t_acc, t_txn, tol, skip=skip)
            fired = matrix._fired(findings, plan.keys(code), attribute_aggregates=True)
            caught[code] = matrix.first_layer(fired)
        out["온전" if not skip else f"{skip[0]} 죽임"] = caught
    return out


def report(count: int, tol_name: str = "엄격") -> str:
    runs = sweep(count, tol_name)
    intact = runs["온전"]
    codes = sorted(c for c in intact if not c.startswith("N"))

    lines = [
        f"# 돌연변이 — 겹을 하나씩 죽인다  (계좌 {count:,}건 · 허용오차 「{tol_name}」)",
        "",
        "| 결함 | 온전 | " + " | ".join(f"{x} 죽임" for x in LAYERS) + " |",
        "|---|---|" + "---|" * len(LAYERS),
    ]
    for code in codes:
        cells = []
        for layer in LAYERS:
            got = runs[f"{layer} 죽임"][code]
            cells.append("**놓침**" if got == "none" else got)
        lines.append(f"| {code} | {intact[code]} | " + " | ".join(cells) + " |")

    lines += ["", "## 겹마다 잃는 것", ""]
    for layer in LAYERS:
        lost = [c for c in codes if runs[f"{layer} 죽임"][c] == "none" and intact[c] != "none"]
        if lost:
            lines.append(f"- **{layer}** — 이 겹이 없으면 {len(lost)}종을 통째로 놓친다: {', '.join(lost)}")
        else:
            lines.append(f"- **{layer}** — 죽여도 놓치는 결함이 **0종**이다. 검출력으로는 값이 없다")

    lines += [
        "",
        "> ⚠️ **「죽여도 0종」은 「잡는 게 없다」가 아니다.** 네 겹이 다 있을 때 그 겹이 "
        "덧붙이는 게 없다는 뜻이고, 뒤 겹이 받아주기 때문이다. 실무가 실제로 하는 건 "
        "겹을 빼는 게 아니라 **앞에서 멈추는 것**이라 따로 재야 한다.",
        "",
        "## 어디서 멈추느냐 — 누적",
        "",
        "| 어디까지 돌리나 | 잡는 결함 | 놓치는 결함 |",
        "|---|---|---|",
    ]
    return "\n".join(lines), codes, runs


def cumulative(count: int, tol_name: str, codes: list) -> list:
    """앞에서 멈췄을 때 무엇을 놓치는가. 겹을 빼는 것과 다른 질문이다."""
    base_acc, base_txn = generate.build(count)
    tol = recon.Tolerance.named(tol_name)

    rows = []
    for label, keep in [
        ("L1 건수만", ["L1"]),
        ("L1+L2 집계까지", ["L1", "L2"]),
        ("L1~L3 건별까지", ["L1", "L2", "L3"]),
        ("L1~L4 전부", LAYERS),
    ]:
        skip = tuple(x for x in LAYERS if x not in keep)
        missed = []
        for fn in defects.ALL_INJECTORS:
            s_acc, s_txn, t_acc, t_txn, plan = defects.apply(
                base_acc, base_txn, only=fn.__name__
            )
            code = plan.codes()[0]
            if code not in codes:
                continue
            findings = recon.run(s_acc, s_txn, t_acc, t_txn, tol, skip=skip)
            fired = matrix._fired(findings, plan.keys(code), attribute_aggregates=True)
            if matrix.first_layer(fired) == "none":
                missed.append(code)
        rows.append(
            f"| {label} | {len(codes) - len(missed)}/{len(codes)} | "
            f"{len(missed)}종 — {', '.join(missed) if missed else '없다'} |"
        )
    return rows


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="겹을 하나씩 죽여본다")
    ap.add_argument("--count", type=int, default=10_000)
    ap.add_argument("--tolerance", default="엄격", choices=recon.Tolerance.grid())
    ap.add_argument("--out")
    args = ap.parse_args()

    text, codes, _ = report(args.count, args.tolerance)
    text = "\n".join([text] + cumulative(args.count, args.tolerance, codes))
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
