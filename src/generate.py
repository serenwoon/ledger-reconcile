"""합성 원장 생성기 — 원천 쪽 한 벌.

규모를 인자로 받는다. 1만 건에서 100만 건까지 같은 코드로 나온다. 나중에
규모 축을 열 때 생성기를 다시 쓰지 않으려고 처음부터 이렇게 뒀다.

시드가 고정이라 같은 인자면 같은 원장이 나온다. 그래서 원장 파일 자체는
저장소에 넣지 않는다 — 이 파일과 인자만 있으면 언제든 되살아난다.
"""

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from . import interest, schema
from . import cli

AS_OF = date(2026, 6, 30)
SEED = 20260812

TAX_TYPES = ["NORMAL", "NORMAL", "NORMAL", "PREFERENTIAL", "EXEMPT"]


def build(count: int, seed: int = SEED, as_of: date = AS_OF):
    rng = random.Random(seed)
    products = interest.load_products()
    codes = sorted(products)

    accounts, txns = [], []
    for i in range(count):
        code = codes[rng.randrange(len(codes))]
        spec = products[code]

        opened = as_of - timedelta(days=rng.randint(31, 1460))
        principal = Decimal(rng.randrange(100_000, 100_000_000, 10_000))
        tax_type = TAX_TYPES[rng.randrange(len(TAX_TYPES))]

        accrued = interest.gross_interest(
            principal,
            spec["rate_bp"],
            opened,
            as_of,
            spec["interest_method"],
            spec["day_basis"],
        )

        account_id = f"A{i:09d}"
        balance = principal

        for j in range(rng.randint(0, 4)):
            deposit = rng.random() < 0.6
            amount = Decimal(rng.randrange(10_000, 5_000_000, 1_000))
            if not deposit:
                amount = -amount
            balance += amount
            txns.append(
                schema.Txn(
                    txn_id=f"T{i:09d}{j:02d}",
                    account_id=account_id,
                    posted_on=opened + timedelta(days=rng.randint(1, max(1, (as_of - opened).days))),
                    amount=amount,
                    txn_type="DEPOSIT" if deposit else "WITHDRAW",
                )
            )

        accounts.append(
            schema.Account(
                account_id=account_id,
                customer_id=f"C{rng.randrange(count // 2 + 1):09d}",
                product_code=code,
                opened_on=opened,
                matures_on=opened + timedelta(days=365 * rng.randint(1, 3)),
                principal=principal,
                rate_bp=spec["rate_bp"],
                interest_method=spec["interest_method"],
                day_basis=spec["day_basis"],
                tax_type=tax_type,
                balance=balance,
                accrued_interest=accrued,
            )
        )

    return accounts, txns


def main() -> None:
    cli.utf8_output()
    ap = argparse.ArgumentParser(description="합성 원장을 만든다")
    ap.add_argument("--count", type=int, default=10_000, help="계좌 수 (기본 1만)")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", default="data/source", help="내보낼 폴더")
    args = ap.parse_args()

    accounts, txns = build(args.count, args.seed)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    schema.write(out / "accounts.csv", accounts, schema.Account)
    schema.write(out / "txns.csv", txns, schema.Txn)

    print(f"계좌 {len(accounts):,}건 · 거래 {len(txns):,}건 → {out}")


if __name__ == "__main__":
    main()
