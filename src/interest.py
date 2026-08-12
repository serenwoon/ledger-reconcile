"""이자 계산.

업계에서 쓰는 표준 방식만 구현한다. 특정 상품의 약관을 옮겨오지 않았고,
세율 같은 법정 수치는 ``config/``에 있다 — 코드에 박으면 바뀐 줄 모르고
쓰게 된다.

여기서 중요한 건 정확한 은행 셈법이 아니라 **원장이 주장하는 값을 믿지 않고
독립적으로 다시 계산한다**는 구조다.

설정은 CSV다. 판이 둘이고 자바 표준 라이브러리에 JSON 파서가 없어서, 애초에
표였던 것을 표로 두기로 했다. 사연은 ``config/README.md``에 있다.
"""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config"

_MODES = {"FLOOR": ROUND_DOWN, "HALF_UP": ROUND_HALF_UP}


def _rows(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_tax(config=None) -> dict:
    """세율과 반올림. 파일은 둘로 갈렸지만 부르는 쪽이 보는 모양은 그대로다."""
    base = Path(config) if config else CONFIG
    return {
        "withholding": {r["tax_type"]: r["withholding_rate"] for r in _rows(base / "tax.csv")},
        "rounding": {r["what"]: r["mode"] for r in _rows(base / "rounding.csv")},
    }


def load_products(config=None) -> dict:
    base = Path(config) if config else CONFIG
    return {
        r["product_code"]: {
            "interest_method": r["interest_method"],
            "day_basis": r["day_basis"],
            "rate_bp": int(r["rate_bp"]),
        }
        for r in _rows(base / "products.csv")
    }


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def basis_days(day_basis: str, on: date) -> Decimal:
    """분모. ACT_ACT는 윤년에만 366이 되므로 그 해에만 결과가 갈린다."""
    if day_basis == "ACT_365":
        return Decimal(365)
    if day_basis == "ACT_ACT":
        return Decimal(366 if _is_leap(on.year) else 365)
    raise ValueError(f"모르는 일수 기준: {day_basis}")


def gross_interest(
    principal: Decimal,
    rate_bp: int,
    opened_on: date,
    as_of: date,
    interest_method: str,
    day_basis: str,
    rounding: str = "FLOOR",
) -> Decimal:
    """세전 이자. 원 미만 처리 방식이 ``rounding``으로 갈린다."""
    days = Decimal((as_of - opened_on).days)
    if days <= 0:
        return Decimal(0)

    rate = Decimal(rate_bp) / Decimal(10000)

    if interest_method == "SIMPLE":
        raw = principal * rate * days / basis_days(day_basis, as_of)
    elif interest_method == "COMPOUND":
        # 월단위 복리. 개월 수는 경과일을 30으로 나눠 정수로 본다.
        months = int(days // 30)
        monthly = rate / Decimal(12)
        raw = principal * ((Decimal(1) + monthly) ** months - Decimal(1))
    else:
        raise ValueError(f"모르는 계산 방식: {interest_method}")

    return raw.quantize(Decimal("1"), rounding=_MODES[rounding])


def withheld(gross: Decimal, tax_type: str, tax_cfg: dict) -> Decimal:
    rate = Decimal(tax_cfg["withholding"][tax_type])
    mode = _MODES[tax_cfg["rounding"]["tax"]]
    return (gross * rate).quantize(Decimal("1"), rounding=mode)
