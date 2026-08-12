"""대조 — 네 겹.

앞의 세 겹은 **옮긴 값이 같은지**를 보고, L4만 **그 값이 애초에 맞는지**를
본다. 원천이 이미 틀려 있으면 L1~L3은 셋 다 초록불이다. 그때 남는 건
원장을 아예 안 믿고 규칙으로 다시 셈하는 길뿐이다.

L4는 원천을 안 본다. 대상과 상품 마스터만 본다. 그게 이 겹이 독립인 이유다.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path

from . import generate, interest, schema

CONFIG = Path(__file__).resolve().parent.parent / "config"

# 계좌 행에서 건별로 맞춰볼 칸. 키 자신은 뺀다.
ROW_FIELDS = [f.name for f in fields(schema.Account) if f.name != "account_id"]
MONEY_FIELDS = {"principal", "balance", "accrued_interest"}


@dataclass(frozen=True)
class Finding:
    layer: str
    key: str  # 집계 겹은 "-"
    kind: str
    detail: str


@dataclass
class Tolerance:
    total_abs: Decimal = Decimal(0)
    total_rel: Decimal = Decimal(0)
    row_abs: Decimal = Decimal(0)

    @classmethod
    def named(cls, name: str = "엄격", config=None):
        for entry in cls._rows(config):
            if entry["name"] == name:
                return cls(
                    Decimal(entry["total_abs"]),
                    Decimal(entry["total_rel"]),
                    Decimal(entry["row_abs"]),
                )
        raise KeyError(name)

    @staticmethod
    def grid(config=None) -> list:
        return [e["name"] for e in Tolerance._rows(config)]

    @staticmethod
    def _rows(config=None) -> list:
        base = Path(config) if config else CONFIG
        with open(base / "tolerance.csv", newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def total_ok(self, a: Decimal, b: Decimal) -> bool:
        gap = abs(a - b)
        return gap <= self.total_abs or gap <= abs(a) * self.total_rel

    def row_ok(self, a: Decimal, b: Decimal) -> bool:
        return abs(a - b) <= self.row_abs


# ── L1. 건수 ────────────────────────────────────────────────────────────

def l1_counts(s_acc, s_txn, t_acc, t_txn, tol) -> list:
    out = []
    for label, a, b in [("계좌", len(s_acc), len(t_acc)), ("거래", len(s_txn), len(t_txn))]:
        if a != b:
            out.append(Finding("L1", "-", f"{label} 건수", f"원천 {a:,} · 대상 {b:,} (차 {b - a:+,})"))
    return out


# ── L2. 금액 합계 ───────────────────────────────────────────────────────

def l2_totals(s_acc, s_txn, t_acc, t_txn, tol) -> list:
    out = []
    sums = [
        ("잔액", sum(a.balance for a in s_acc), sum(a.balance for a in t_acc)),
        ("미수이자", sum(a.accrued_interest for a in s_acc), sum(a.accrued_interest for a in t_acc)),
        ("거래액", sum(t.amount for t in s_txn), sum(t.amount for t in t_txn)),
    ]
    for label, a, b in sums:
        if not tol.total_ok(a, b):
            out.append(Finding("L2", "-", f"{label} 합계", f"차 {b - a:+,}"))
    return out


# ── L3. 건별 ────────────────────────────────────────────────────────────

def l3_rows(s_acc, s_txn, t_acc, t_txn, tol) -> list:
    out = []
    s_index = {a.account_id: a for a in s_acc}
    t_counts = Counter(a.account_id for a in t_acc)
    t_index = {}
    for a in t_acc:
        t_index.setdefault(a.account_id, a)

    for key, n in t_counts.items():
        if n > 1:
            out.append(Finding("L3", key, "중복 키", f"대상에 {n}번"))

    for key in s_index.keys() - t_index.keys():
        out.append(Finding("L3", key, "대상 누락", "원천에만 있다"))
    for key in t_index.keys() - s_index.keys():
        out.append(Finding("L3", key, "대상 추가", "대상에만 있다"))

    for key in s_index.keys() & t_index.keys():
        a, b = s_index[key], t_index[key]
        for name in ROW_FIELDS:
            x, y = getattr(a, name), getattr(b, name)
            if name in MONEY_FIELDS:
                if not tol.row_ok(x, y):
                    out.append(Finding("L3", key, name, f"{x} → {y}"))
            elif x != y:
                out.append(Finding("L3", key, name, f"{x} → {y}"))

    # 거래도 건별로 본다. 계좌만 맞춰보면 거래 원장의 결함은 집계에서만
    # 울리고 어느 건인지 끝내 못 짚는다.
    s_txn_index = {t.txn_id: t for t in s_txn}
    t_txn_index = {t.txn_id: t for t in t_txn}
    for key in s_txn_index.keys() - t_txn_index.keys():
        out.append(Finding("L3", key, "거래 누락", "원천에만 있다"))
    for key in t_txn_index.keys() - s_txn_index.keys():
        out.append(Finding("L3", key, "거래 추가", "대상에만 있다"))
    for key in s_txn_index.keys() & t_txn_index.keys():
        a, b = s_txn_index[key], t_txn_index[key]
        if not tol.row_ok(a.amount, b.amount):
            out.append(Finding("L3", key, "거래액", f"{a.amount} → {b.amount}"))
        if a.posted_on != b.posted_on or a.txn_type != b.txn_type:
            out.append(Finding("L3", key, "거래 속성", f"{a.posted_on}/{a.txn_type} → {b.posted_on}/{b.txn_type}"))
    return out


# ── L4. 재계산 — 원천을 보지 않는다 ─────────────────────────────────────

def l4_recompute(s_acc, s_txn, t_acc, t_txn, tol, as_of=generate.AS_OF) -> list:
    """대상 원장과 상품 마스터만 본다.

    세 가지를 묻는다. 원장이 적어둔 계산 규칙이 상품 마스터와 맞는가.
    미수이자를 마스터 규칙으로 다시 셈하면 같은 값이 나오는가. 잔액이
    원금과 거래 합계로 설명되는가.
    """
    out = []
    products = interest.load_products()

    moved = Counter()
    for t in t_txn:
        if t.posted_on <= as_of:  # 기준시각 뒤 거래는 안 센다
            moved[t.account_id] += t.amount

    for a in t_acc:
        spec = products.get(a.product_code)
        if spec is None:
            out.append(Finding("L4", a.account_id, "모르는 상품", a.product_code))
            continue

        if a.interest_method != spec["interest_method"]:
            out.append(Finding("L4", a.account_id, "계산방식 불일치",
                               f"원장 {a.interest_method} · 마스터 {spec['interest_method']}"))
        if a.day_basis != spec["day_basis"]:
            out.append(Finding("L4", a.account_id, "일수기준 불일치",
                               f"원장 {a.day_basis} · 마스터 {spec['day_basis']}"))

        expected = interest.gross_interest(
            a.principal, spec["rate_bp"], a.opened_on, as_of,
            spec["interest_method"], spec["day_basis"],
        )
        if not tol.row_ok(expected, a.accrued_interest):
            out.append(Finding("L4", a.account_id, "미수이자 재계산",
                               f"원장 {a.accrued_interest} · 재계산 {expected}"))

        settled = a.principal + moved.get(a.account_id, Decimal(0))
        if not tol.row_ok(settled, a.balance):
            out.append(Finding("L4", a.account_id, "잔액 불변식",
                               f"원장 {a.balance} · 원금+거래 {settled}"))
    return out


LAYERS = [("L1", l1_counts), ("L2", l2_totals), ("L3", l3_rows), ("L4", l4_recompute)]


def run(s_acc, s_txn, t_acc, t_txn, tol=None, skip=()) -> list:
    """네 겹을 차례로 돌린다. ``skip``에 든 겹은 죽인다 (돌연변이용)."""
    tol = tol or Tolerance()
    out = []
    for name, fn in LAYERS:
        if name in skip:
            continue
        out.extend(fn(s_acc, s_txn, t_acc, t_txn, tol))
    return out
