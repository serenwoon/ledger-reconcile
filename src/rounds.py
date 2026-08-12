"""차수 — 리허설을 여러 번 돌리고 결과를 견준다.

이행은 한 번에 끝나지 않는다. 리허설을 몇 차례 돌리고 그때마다 대조한다.
그러면 질문이 「이번에 무엇이 틀렸나」에서 **「지난번 대비 무엇이 달라졌나」**
로 옮겨간다.

한 차수만 보면 결함 목록이 나온다. 두 차수를 견주면 **고쳐졌는지**가 나온다.
세 차수를 견주면 **고쳤다던 것이 다시 나왔는지**가 나온다. 마지막 것이
차수를 쌓는 진짜 이유다.

    python -m src.rounds run --round 1
    python -m src.rounds run --round 2
    python -m src.rounds diff
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import defects, generate, recon
from . import cli

ROUNDS = Path("rounds")

# 리허설 시나리오. 차수가 갈수록 고쳐지지만 하나가 되살아난다.
SCENARIO = {
    1: [f.__name__ for f in defects.ALL_INJECTORS],
    2: ["d01_missing", "d05_offset", "d07_code_mapping", "c09_method",
        "c11_invariant", "n01_representation", "n02_code_scheme", "n03_cutoff"],
    3: ["d05_offset", "c11_invariant", "d03_truncate",
        "n01_representation", "n02_code_scheme", "n03_cutoff"],
}


def _identity(f: recon.Finding) -> str:
    """무엇이 같은 지적인가. 값(detail)은 뺀다 — 값이 바뀌어도 같은 지적이다."""
    return f"{f.layer}|{f.key}|{f.kind}"


def run(number: int, count: int = 10_000, tol_name: str = "엄격",
        out: Path = ROUNDS) -> dict:
    """한 차수를 돌리고 결과를 남긴다."""
    names = SCENARIO.get(number, SCENARIO[max(SCENARIO)])
    base_acc, base_txn = generate.build(count)
    s_acc, s_txn, t_acc, t_txn, plan = defects.apply(base_acc, base_txn, only=names)
    findings = recon.run(s_acc, s_txn, t_acc, t_txn, recon.Tolerance.named(tol_name))

    snapshot = {
        "round": number,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": count,
        "tolerance": tol_name,
        "injected": sorted(plan.codes()),
        "findings": [asdict(f) for f in findings],
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / f"round_{number:02d}.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )
    return snapshot


def load(out: Path = ROUNDS) -> list:
    return [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(out.glob("round_*.json"))
    ]


def compare(snapshots: list) -> list:
    """차수마다 신규·해소·잔존·재발을 센다.

    재발은 **두 차수 전에 있었고 바로 앞 차수에서 사라졌는데 다시 나온 것**이다.
    두 차수만으로는 안 보인다. 조치가 됐다고 넘어간 뒤에 되살아난 것이라
    잔존보다 무겁다.
    """
    out, seen = [], []
    for i, snap in enumerate(snapshots):
        now = {_identity(recon.Finding(**f)) for f in snap["findings"]}
        prev = seen[-1] if seen else set()
        ever_before = set().union(*seen[:-1]) if len(seen) > 1 else set()

        신규 = now - prev - ever_before
        out.append({
            "round": snap["round"],
            "총": len(now),
            "신규": len(신규),
            "잔존": len(now & prev),
            "해소": len(prev - now),
            "재발": len((now & ever_before) - prev),
            "재발목록": sorted((now & ever_before) - prev),
            # 집계 겹에서 새로 울린 것. 계좌가 새로 생길 수는 없으니
            # 이건 **가려져 있던 게 드러난 것**이다.
            "가림해제": sorted(k for k in 신규 if k.split("|")[1] == "-") if i else [],
        })
        seen.append(now)
    return out


def report(out: Path = ROUNDS) -> str:
    snapshots = load(out)
    if not snapshots:
        return "차수가 없다. 먼저 `python -m src.rounds run --round 1`."

    rows = compare(snapshots)
    lines = ["# 차수 간 대조", "",
             "| 차수 | 지적 | 신규 | 잔존 | 해소 | **재발** |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        재발 = f"**{r['재발']}**" if r["재발"] else "0"
        lines.append(
            f"| {r['round']}차 | {r['총']} | {r['신규']} | {r['잔존']} | {r['해소']} | {재발} |"
        )

    가림 = [r for r in rows if r["가림해제"]]
    if 가림:
        lines += ["", "## 가림 해제 — 앞 차수에 없다가 집계 겹에서 새로 울린 것", "",
                  "계좌가 새로 생길 수는 없다. 앞 차수에 조용하던 집계 겹이 뒤 차수에 우는 것은 "
                  "**있던 결함이 서로를 가리다가 한쪽이 고쳐지면서 드러난 것**이다.", "",
                  "> 🔴 고칠수록 지적이 늘어 보이는 구간이 생긴다. 나빠진 게 아니라 "
                  "**그동안 안 보이던 것이다.**", ""]
        for r in 가림:
            for k in r["가림해제"]:
                lines.append(f"- **{r['round']}차** `{k}`")

    있음 = [r for r in rows if r["재발"]]
    if 있음:
        lines += ["", "## 🔴 재발 — 사라졌다가 다시 나온 지적", "",
                  "조치가 됐다고 넘어간 뒤에 되살아난 것이다. **잔존보다 무겁다** — "
                  "잔존은 아직 안 고친 것이고 재발은 고쳤다고 한 것이다.", ""]
        for r in 있음:
            lines.append(f"**{r['round']}차** — {r['재발']}건")
            for k in r["재발목록"][:5]:
                lines.append(f"- `{k}`")
            if len(r["재발목록"]) > 5:
                lines.append(f"- … 그리고 {len(r['재발목록']) - 5}건")
    else:
        lines += ["", "재발은 없다."]
    return "\n".join(lines)


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="리허설 차수를 돌리고 견준다")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="한 차수를 돌린다")
    r.add_argument("--round", type=int, required=True)
    r.add_argument("--count", type=int, default=10_000)
    r.add_argument("--tolerance", default="엄격", choices=recon.Tolerance.grid())
    r.add_argument("--dir", default=str(ROUNDS))

    d = sub.add_parser("diff", help="쌓인 차수를 견준다")
    d.add_argument("--dir", default=str(ROUNDS))
    d.add_argument("--out")

    args = ap.parse_args()
    if args.cmd == "run":
        snap = run(args.round, args.count, args.tolerance, Path(args.dir))
        print(f"{snap['round']}차 — 심은 결함 {len(snap['injected'])}종 · "
              f"지적 {len(snap['findings']):,}건 → {args.dir}")
    else:
        text = report(Path(args.dir))
        if args.out:
            p = Path(args.out)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(text)


if __name__ == "__main__":
    main()
