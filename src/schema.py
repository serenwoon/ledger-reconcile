"""원장 스키마와 입출력.

금액은 전부 ``Decimal``이다. ``float``을 쓰면 계산기가 스스로 반올림 오차를
만들어내고, 그러면 우리가 심은 반올림 결함과 구분되지 않는다. 재려는 것이
계산 오차인데 도구가 오차를 보태면 측정 자체가 무의미해진다.

금리는 basis point 정수로 둔다. 3.5%는 ``350``이다. 같은 이유다.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal

WON = Decimal("1")
SUB_WON = Decimal("0.01")


@dataclass
class Account:
    """계좌 원장 한 줄."""

    account_id: str
    customer_id: str
    product_code: str
    opened_on: date
    matures_on: date
    principal: Decimal
    rate_bp: int
    interest_method: str  # SIMPLE | COMPOUND
    day_basis: str  # ACT_365 | ACT_ACT
    tax_type: str  # NORMAL | PREFERENTIAL | EXEMPT
    balance: Decimal
    accrued_interest: Decimal  # 원장이 주장하는 값. L4가 이걸 다시 계산한다


@dataclass
class Txn:
    """거래 원장 한 줄. 입금이 양수, 출금이 음수다."""

    txn_id: str
    account_id: str
    posted_on: date
    amount: Decimal
    txn_type: str  # DEPOSIT | WITHDRAW


_PARSERS = {
    "date": date.fromisoformat,
    "Decimal": Decimal,
    "int": int,
    "str": str,
}


def _parse(row: dict, cls):
    out = {}
    for f in fields(cls):
        raw = row[f.name]
        out[f.name] = _PARSERS[f.type.split(".")[-1]](raw)
    return cls(**out)


def _serialise(value):
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def write(path, rows, cls) -> None:
    names = [f.name for f in fields(cls)]
    # newline="" 없이 쓰면 윈도우에서 빈 줄이 한 줄 걸러 들어간다.
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(names)
        for row in rows:
            writer.writerow([_serialise(getattr(row, n)) for n in names])


def read(path, cls) -> list:
    with open(path, newline="", encoding="utf-8") as fh:
        return [_parse(row, cls) for row in csv.DictReader(fh)]
