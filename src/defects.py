"""결함과 정상 차이를 심는다.

원천 원장에서 대상 원장을 만들면서 알려진 결함을 넣는다. 무엇을 어디에
넣었는지 전부 기록해두고, 나중에 대조기가 그중 몇 개를 찾아내는지 센다.

두 가지가 설계의 전부다.

**결함은 세 갈래다.** 대상에만 넣는 것(집계가 잡는다) · 대상에만 넣되 총액이
안 변하는 것(건별만 잡는다) · **양쪽에 똑같이 넣는 것**. 셋째가 이 도구의
존재 이유다. 두 원장이 서로 같으면 대조로는 아무것도 안 나온다. 규칙으로
다시 계산하는 수밖에 없다.

**결함 인스턴스 수는 원장 규모와 무관하게 고정이다.** 잘못된 매핑 규칙 하나는
특정 상품에만 걸리고, 잘못 돈 배치 하나는 그날 것에만 걸린다. 건수가 원장을
따라 늘지 않는다. 그래서 원장이 커질수록 같은 결함이 총액에서 차지하는 몫이
작아지고, 상대 허용오차 안으로 묻힌다 — 2단계에서 잴 것이 이것이다.
"""

from __future__ import annotations

import argparse
import random
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from . import generate, interest, schema
from . import cli

SEED = 77
INSTANCES = 20  # 결함 유형당. 🔴 원장 규모와 무관하게 고정이다


class Plan:
    """무엇을 어디에 심었는지 적어두는 대장."""

    def __init__(self):
        self.rows = []

    def note(self, code: str, key: str) -> None:
        self.rows.append({"defect": code, "key": key})

    def keys(self, code: str) -> set:
        return {r["key"] for r in self.rows if r["defect"] == code}

    def codes(self) -> list:
        return sorted({r["defect"] for r in self.rows})


# ── 어디에 심을지 고르는 법 ─────────────────────────────────────────────
#
# 🔴 인덱스가 아니라 **계좌번호**로 고른다.
#
# 인덱스로 고르면 앞선 결함이 행을 지우거나 더한 만큼 `len(acc)`가 달라지고,
# 그러면 뒤에 오는 결함이 **다른 계좌를 집는다.** 차수를 견줄 때 이게 치명적이다
# — 결함 하나를 빼는 순간 남은 결함이 전부 자리를 옮겨 「신규」로 잡힌다.
# 계좌번호는 원본 원장이 정하는 것이라 무엇이 먼저 돌았든 흔들리지 않는다.

def _index(rows, attr: str = "account_id") -> dict:
    return {getattr(r, attr): i for i, r in enumerate(rows)}


def _pick(rng, universe: list, n: int) -> list:
    return rng.sample(universe, min(n, len(universe)))


# ── 갈래 A. 대상에만 넣는다 — 총건수나 총액이 바뀐다 ────────────────────

def d01_missing(acc, txn, rng, plan, uni):
    """누락 — 계좌 행을 지운다."""
    gone = set(_pick(rng, uni["accounts"], INSTANCES))
    for key in gone:
        plan.note("D01_누락", key)
    return [a for a in acc if a.account_id not in gone], txn


def d02_duplicate(acc, txn, rng, plan, uni):
    """중복 — 같은 계좌를 한 번 더 넣는다."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("D02_중복", key)
        acc.append(replace(acc[idx[key]]))
    return acc, txn


def d03_truncate(acc, txn, rng, plan, uni):
    """절사 — 미수이자를 백 원 단위로 버린다. 한 방향이라 총액에 쌓인다."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("D03_절사", key)
        i = idx[key]
        acc[i] = replace(acc[i], accrued_interest=(acc[i].accrued_interest // 100) * 100)
    return acc, txn


def d04_sign_flip(acc, txn, rng, plan, uni):
    """부호 반전 — 출금을 입금으로 적는다."""
    idx = _index(txn, "txn_id")
    for key in _pick(rng, uni["txns"], INSTANCES):
        if key not in idx:
            continue
        plan.note("D04_부호반전", key)
        i = idx[key]
        txn[i] = replace(txn[i], amount=-txn[i].amount)
    return acc, txn


# ── 갈래 B. 대상에만 넣되 총액이 안 변한다 — 건별로만 보인다 ───────────

def _pairs(rng, uni, idx):
    """🔴 짝을 **먼저 짓고** 거른다.

    거른 뒤에 짝을 지으면 하나가 빠지는 순간 그 뒤가 전부 밀린다 —
    `[a,b,c,d]`에서 b가 빠지면 (a,b)(c,d)가 (a,c)로 바뀐다. 앞선 결함이
    계좌 하나를 지웠을 뿐인데 상계가 통째로 다른 자리에 심긴다.
    먼저 짝을 지으면 **지워진 계좌가 낀 짝만** 빠진다.
    """
    picked = _pick(rng, uni["accounts"], INSTANCES * 2)
    return [(a, b) for a, b in zip(picked[::2], picked[1::2]) if a in idx and b in idx]


def d05_offset(acc, txn, rng, plan, uni):
    """상계 — 한쪽에 더한 만큼 다른 쪽에서 뺀다. 건수도 총액도 그대로다."""
    idx = _index(acc)
    for ka, kb in _pairs(rng, uni, idx):
        amount = Decimal(rng.randrange(1_000, 500_000, 1_000))
        plan.note("D05_상계", ka)
        plan.note("D05_상계", kb)
        a, b = idx[ka], idx[kb]
        acc[a] = replace(acc[a], balance=acc[a].balance + amount)
        acc[b] = replace(acc[b], balance=acc[b].balance - amount)
    return acc, txn


def d06_swap(acc, txn, rng, plan, uni):
    """계좌 뒤바뀜 — 두 계좌의 잔액이 서로 바뀐다. 총액이 완전히 같다."""
    idx = _index(acc)
    for ka, kb in _pairs(rng, uni, idx):
        plan.note("D06_뒤바뀜", ka)
        plan.note("D06_뒤바뀜", kb)
        a, b = idx[ka], idx[kb]
        acc[a], acc[b] = (
            replace(acc[a], balance=acc[b].balance),
            replace(acc[b], balance=acc[a].balance),
        )
    return acc, txn


def d07_code_mapping(acc, txn, rng, plan, uni):
    """코드 매핑 오류 — 과세구분만 틀리게 붙는다. 금액이 안 변한다."""
    wrong = {"NORMAL": "PREFERENTIAL", "PREFERENTIAL": "EXEMPT", "EXEMPT": "NORMAL"}
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("D07_코드매핑", key)
        i = idx[key]
        acc[i] = replace(acc[i], tax_type=wrong[acc[i].tax_type])
    return acc, txn


def d08_date_offset(acc, txn, rng, plan, uni):
    """날짜 오프셋 — 개설일이 하루 밀린다. 잔액은 같고 이자만 달라진다."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("D08_날짜오프셋", key)
        i = idx[key]
        acc[i] = replace(acc[i], opened_on=acc[i].opened_on + timedelta(days=1))
    return acc, txn


# ── 갈래 C. 🔴 양쪽에 똑같이 넣는다 — 대조로는 원리적으로 못 잡는다 ────

def c09_method(acc, rng, plan, uni):
    """계산방식 오적용 — 상품 마스터는 단리인데 원장이 복리로 적혀 있다."""
    flip = {"SIMPLE": "COMPOUND", "COMPOUND": "SIMPLE"}
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("C09_계산방식", key)
        i = idx[key]
        method = flip[acc[i].interest_method]
        acc[i] = replace(
            acc[i],
            interest_method=method,
            accrued_interest=interest.gross_interest(
                acc[i].principal, acc[i].rate_bp, acc[i].opened_on,
                generate.AS_OF, method, acc[i].day_basis,
            ),
        )
    return acc


def c10_day_basis(acc, rng, plan, uni):
    """일수 기준 차이 — 365와 실제일수가 뒤바뀐다. 윤년에만 값이 갈린다."""
    flip = {"ACT_365": "ACT_ACT", "ACT_ACT": "ACT_365"}
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("C10_일수기준", key)
        i = idx[key]
        basis = flip[acc[i].day_basis]
        acc[i] = replace(
            acc[i],
            day_basis=basis,
            accrued_interest=interest.gross_interest(
                acc[i].principal, acc[i].rate_bp, acc[i].opened_on,
                generate.AS_OF, acc[i].interest_method, basis,
            ),
        )
    return acc


def c11_invariant(acc, rng, plan, uni):
    """잔액 불변식 위반 — 잔액이 원금과 거래 합계로 설명되지 않는다."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("C11_불변식", key)
        i = idx[key]
        acc[i] = replace(acc[i], balance=acc[i].balance + Decimal(rng.randrange(1_000, 90_000, 1_000)))
    return acc


# ── 정상 차이. 차이가 나는 게 맞는 것들 ────────────────────────────────

def n01_representation(acc, txn, rng, plan, uni):
    """표현 차이 — 원천이 버림, 대상이 반올림. 규격상 허용된 범위다."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("N01_표현차이", key)
        a = acc[idx[key]]
        acc[idx[key]] = replace(
            a,
            accrued_interest=interest.gross_interest(
                a.principal, a.rate_bp, a.opened_on, generate.AS_OF,
                a.interest_method, a.day_basis, rounding="HALF_UP",
            ),
        )
    return acc, txn


def n02_code_scheme(acc, txn, rng, plan, uni):
    """코드 체계 변경 — 매핑표에 따라 의도적으로 바꾼 상품코드."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("N02_코드체계", key)
        i = idx[key]
        acc[i] = replace(acc[i], product_code=acc[i].product_code.replace("DP-", "DEP"))
    return acc, txn


def n03_cutoff(acc, txn, rng, plan, uni):
    """기준시점 경계 — 기준시각 뒤에 들어온 정상 거래. 대상에만 있는 게 맞다."""
    idx = _index(acc)
    for key in _pick(rng, uni["accounts"], INSTANCES):
        if key not in idx:
            continue
        plan.note("N03_기준시점", key)
        amount = Decimal(rng.randrange(10_000, 300_000, 1_000))
        # 거래번호를 계좌번호에서 뽑는다. 순번으로 매기면 차수마다 달라진다.
        txn.append(
            schema.Txn(
                txn_id=f"TLATE{key}",
                account_id=key,
                posted_on=generate.AS_OF + timedelta(days=1),
                amount=amount,
                txn_type="DEPOSIT",
            )
        )
        i = idx[key]
        acc[i] = replace(acc[i], balance=acc[i].balance + amount)
    return acc, txn


TARGET_ONLY = [d01_missing, d02_duplicate, d03_truncate, d04_sign_flip,
               d05_offset, d06_swap, d07_code_mapping, d08_date_offset]
BOTH_SIDES = [c09_method, c10_day_basis, c11_invariant]
NORMAL = [n01_representation, n02_code_scheme, n03_cutoff]


def apply(accounts, txns, seed: int = SEED, only=None):
    """원천과 대상을 함께 돌려준다. 갈래 C는 원천에도 들어간다.

    ``only``에 함수 이름 하나나 목록을 주면 그것만 심는다. 결함을 하나씩
    격리해서 돌려야 **어느 겹이 그 결함을 잡았는지** 말할 수 있다. 전부 한꺼번에
    심으면 집계 겹이 울려도 누구 때문인지 못 가린다.

    목록을 주는 쪽은 차수용이다 — 리허설마다 남아 있는 결함이 달라진다.
    """
    plan = Plan()
    picked = {only} if isinstance(only, str) else (set(only) if only is not None else None)

    def wanted(fns):
        return [f for f in fns if picked is None or f.__name__ in picked]

    def rng_for(fn):
        """🔴 주입기마다 독립 난수를 준다.

        공유 난수를 쓰면 **결함 하나를 빼는 순간 남은 결함들이 다른 계좌를
        고른다.** 스트림이 밀리기 때문이다. 그러면 차수를 견줄 때 같은 결함이
        다른 자리에 심겨서 전부 「신규」로 잡힌다 — 비교가 통째로 무의미해진다.
        """
        return random.Random(f"{seed}:{fn.__name__}")

    # 고를 대상은 **원본 원장**이 정한다. 앞선 결함이 무엇을 지우고 더했든
    # 이 목록은 안 흔들린다.
    uni = {
        "accounts": [a.account_id for a in accounts],
        "txns": [t.txn_id for t in txns],
    }

    source_acc = [replace(a) for a in accounts]
    for fn in wanted(BOTH_SIDES):
        source_acc = fn(source_acc, rng_for(fn), plan, uni)

    target_acc = [replace(a) for a in source_acc]
    target_txn = [replace(t) for t in txns]
    for fn in wanted(TARGET_ONLY + NORMAL):
        target_acc, target_txn = fn(target_acc, target_txn, rng_for(fn), plan, uni)

    return source_acc, list(txns), target_acc, target_txn, plan


ALL_INJECTORS = TARGET_ONLY + BOTH_SIDES + NORMAL


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="결함과 정상 차이를 심는다")
    ap.add_argument("--count", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    accounts, txns = generate.build(args.count)
    s_acc, s_txn, t_acc, t_txn, plan = apply(accounts, txns, args.seed)

    out = Path(args.out)
    (out / "source").mkdir(parents=True, exist_ok=True)
    (out / "target").mkdir(parents=True, exist_ok=True)
    schema.write(out / "source" / "accounts.csv", s_acc, schema.Account)
    schema.write(out / "source" / "txns.csv", s_txn, schema.Txn)
    schema.write(out / "target" / "accounts.csv", t_acc, schema.Account)
    schema.write(out / "target" / "txns.csv", t_txn, schema.Txn)

    for code in plan.codes():
        print(f"  {code:<16} {len(plan.keys(code)):>4}건")
    print(f"원천 {len(s_acc):,} · 대상 {len(t_acc):,} → {out}")


if __name__ == "__main__":
    main()
