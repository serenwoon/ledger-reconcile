package ledger;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Function;

/**
 * 대조 — 네 겹.
 *
 * <p>앞의 세 겹은 <b>옮긴 값이 같은지</b>를 보고, L4만 <b>그 값이 애초에 맞는지</b>를
 * 본다. 원천이 이미 틀려 있으면 L1~L3은 셋 다 초록불이다. 그때 남는 건 원장을 아예
 * 안 믿고 규칙으로 다시 셈하는 길뿐이다.
 *
 * <p>L4는 원천을 안 본다. 대상과 상품 마스터만 본다. 그게 이 겹이 독립인 이유다.
 *
 * <p>지적의 {@code kind}는 계약이다. 한글 철자가 그대로 맞아야 하고, 칸이 어긋난
 * 경우에는 <b>CSV 헤더 표기</b>를 쓴다. 자바가 {@code accruedInterest}로 읽어도
 * 지적에는 {@code accrued_interest}로 적는다.
 */
public final class Recon {

    private Recon() {}

    /**
     * 원장의 기준시각. 파이썬 판은 {@code generate.AS_OF}에 있다.
     *
     * <p>두 판이 같은 값을 따로 들고 있으니 어긋날 수 있다. 계약이
     * {@code params.as_of}로 이 값을 들고 있으므로, 계약을 돌릴 때는 상수를 쓰지 말고
     * 파일에서 읽어 넘긴다.
     */
    public static final LocalDate DEFAULT_AS_OF = LocalDate.of(2026, 6, 30);

    /**
     * 계좌 행에서 건별로 맞춰볼 칸. 키 자신은 뺀다.
     *
     * <p>이름은 CSV 헤더 표기다. 이 목록이 지적의 {@code kind}가 되므로 자바식 이름을
     * 쓰면 계약이 깨진다. 순서는 파이썬 판의 칸 순서와 같게 둔다.
     */
    private static final List<Column> ROW_COLUMNS = List.of(
            new Column("customer_id", Account::customerId, false),
            new Column("product_code", Account::productCode, false),
            new Column("opened_on", Account::openedOn, false),
            new Column("matures_on", Account::maturesOn, false),
            new Column("principal", Account::principal, true),
            new Column("rate_bp", Account::rateBp, false),
            new Column("interest_method", Account::interestMethod, false),
            new Column("day_basis", Account::dayBasis, false),
            new Column("tax_type", Account::taxType, false),
            new Column("balance", Account::balance, true),
            new Column("accrued_interest", Account::accruedInterest, true));

    /** {@code money}면 허용오차로 견주고, 아니면 값이 같은지만 본다. */
    private record Column(String name, Function<Account, Object> value, boolean money) {}

    /** 원장 네 벌. 인자를 넷씩 끌고 다니지 않으려고 묶었다. */
    public record Ledgers(
            List<Account> sourceAccounts,
            List<Txn> sourceTxns,
            List<Account> targetAccounts,
            List<Txn> targetTxns) {}

    // ── L1. 건수 ────────────────────────────────────────────────────────

    public static List<Finding> l1Counts(Ledgers l, Tolerance tol) {
        List<Finding> out = new ArrayList<>();
        count(out, "계좌", l.sourceAccounts().size(), l.targetAccounts().size());
        count(out, "거래", l.sourceTxns().size(), l.targetTxns().size());
        return out;
    }

    private static void count(List<Finding> out, String label, int a, int b) {
        if (a != b) {
            out.add(new Finding("L1", Finding.NO_KEY, label + " 건수",
                    "원천 %,d · 대상 %,d (차 %+,d)".formatted(a, b, b - a)));
        }
    }

    // ── L2. 금액 합계 ───────────────────────────────────────────────────

    public static List<Finding> l2Totals(Ledgers l, Tolerance tol) {
        List<Finding> out = new ArrayList<>();
        total(out, tol, "잔액",
                sum(l.sourceAccounts(), Account::balance), sum(l.targetAccounts(), Account::balance));
        total(out, tol, "미수이자",
                sum(l.sourceAccounts(), Account::accruedInterest),
                sum(l.targetAccounts(), Account::accruedInterest));
        total(out, tol, "거래액",
                sum(l.sourceTxns(), Txn::amount), sum(l.targetTxns(), Txn::amount));
        return out;
    }

    private static void total(
            List<Finding> out, Tolerance tol, String label, BigDecimal a, BigDecimal b) {
        if (!tol.totalOk(a, b)) {
            out.add(new Finding("L2", Finding.NO_KEY, label + " 합계",
                    "차 " + b.subtract(a).toPlainString()));
        }
    }

    private static <T> BigDecimal sum(List<T> rows, Function<T, BigDecimal> get) {
        BigDecimal acc = BigDecimal.ZERO;
        for (T row : rows) {
            acc = acc.add(get.apply(row));
        }
        return acc;
    }

    // ── L3. 건별 ────────────────────────────────────────────────────────

    public static List<Finding> l3Rows(Ledgers l, Tolerance tol) {
        List<Finding> out = new ArrayList<>();

        Map<String, Account> source = index(l.sourceAccounts(), Account::accountId);
        Map<String, Account> target = index(l.targetAccounts(), Account::accountId);

        Map<String, Integer> seen = new LinkedHashMap<>();
        for (Account a : l.targetAccounts()) {
            seen.merge(a.accountId(), 1, Integer::sum);
        }
        seen.forEach((key, n) -> {
            if (n > 1) {
                out.add(new Finding("L3", key, "중복 키", "대상에 %d번".formatted(n)));
            }
        });

        for (String key : only(source, target)) {
            out.add(new Finding("L3", key, "대상 누락", "원천에만 있다"));
        }
        for (String key : only(target, source)) {
            out.add(new Finding("L3", key, "대상 추가", "대상에만 있다"));
        }

        for (String key : both(source, target)) {
            Account a = source.get(key);
            Account b = target.get(key);
            for (Column c : ROW_COLUMNS) {
                Object x = c.value().apply(a);
                Object y = c.value().apply(b);
                if (c.money()) {
                    // 목록을 우리가 쥐고 있어서 money 칸은 반드시 BigDecimal이다.
                    if (!tol.rowOk((BigDecimal) x, (BigDecimal) y)) {
                        out.add(new Finding("L3", key, c.name(), x + " → " + y));
                    }
                } else if (!Objects.equals(x, y)) {
                    out.add(new Finding("L3", key, c.name(), x + " → " + y));
                }
            }
        }

        // 거래도 건별로 본다. 계좌만 맞춰보면 거래 원장의 결함은 집계에서만 울리고
        // 어느 건인지 끝내 못 짚는다.
        Map<String, Txn> sourceTxn = index(l.sourceTxns(), Txn::txnId);
        Map<String, Txn> targetTxn = index(l.targetTxns(), Txn::txnId);

        for (String key : only(sourceTxn, targetTxn)) {
            out.add(new Finding("L3", key, "거래 누락", "원천에만 있다"));
        }
        for (String key : only(targetTxn, sourceTxn)) {
            out.add(new Finding("L3", key, "거래 추가", "대상에만 있다"));
        }
        for (String key : both(sourceTxn, targetTxn)) {
            Txn a = sourceTxn.get(key);
            Txn b = targetTxn.get(key);
            if (!tol.rowOk(a.amount(), b.amount())) {
                out.add(new Finding("L3", key, "거래액", a.amount() + " → " + b.amount()));
            }
            if (!Objects.equals(a.postedOn(), b.postedOn())
                    || !Objects.equals(a.txnType(), b.txnType())) {
                out.add(new Finding("L3", key, "거래 속성",
                        "%s/%s → %s/%s".formatted(
                                a.postedOn(), a.txnType(), b.postedOn(), b.txnType())));
            }
        }
        return out;
    }

    /** 키가 겹치면 먼저 나온 행이 이긴다. 중복 자체는 위에서 따로 짚는다. */
    private static <T> Map<String, T> index(List<T> rows, Function<T, String> key) {
        Map<String, T> out = new LinkedHashMap<>();
        for (T row : rows) {
            out.putIfAbsent(key.apply(row), row);
        }
        return out;
    }

    private static Set<String> only(Map<String, ?> a, Map<String, ?> b) {
        Set<String> out = new LinkedHashSet<>(a.keySet());
        out.removeAll(b.keySet());
        return out;
    }

    private static Set<String> both(Map<String, ?> a, Map<String, ?> b) {
        Set<String> out = new LinkedHashSet<>(a.keySet());
        out.retainAll(b.keySet());
        return out;
    }

    // ── L4. 재계산 — 원천을 보지 않는다 ─────────────────────────────────

    /**
     * 대상 원장과 상품 마스터만 본다.
     *
     * <p>세 가지를 묻는다. 원장이 적어둔 계산 규칙이 상품 마스터와 맞는가. 미수이자를
     * 마스터 규칙으로 다시 셈하면 같은 값이 나오는가. 잔액이 원금과 거래 합계로
     * 설명되는가.
     */
    public static List<Finding> l4Recompute(
            Ledgers l, Tolerance tol, Config config, LocalDate asOf) {
        List<Finding> out = new ArrayList<>();

        Map<String, BigDecimal> moved = new HashMap<>();
        for (Txn t : l.targetTxns()) {
            if (!t.postedOn().isAfter(asOf)) { // 기준시각 뒤 거래는 안 센다
                moved.merge(t.accountId(), t.amount(), BigDecimal::add);
            }
        }

        for (Account a : l.targetAccounts()) {
            String key = a.accountId();
            Config.Product spec = config.product(a.productCode());
            if (spec == null) {
                out.add(new Finding("L4", key, "모르는 상품", a.productCode()));
                continue;
            }

            if (a.interestMethod() != spec.interestMethod()) {
                out.add(new Finding("L4", key, "계산방식 불일치",
                        "원장 %s · 마스터 %s".formatted(a.interestMethod(), spec.interestMethod())));
            }
            if (a.dayBasis() != spec.dayBasis()) {
                out.add(new Finding("L4", key, "일수기준 불일치",
                        "원장 %s · 마스터 %s".formatted(a.dayBasis(), spec.dayBasis())));
            }

            BigDecimal expected = Interest.grossInterest(
                    a.principal(), spec.rateBp(), a.openedOn(), asOf,
                    spec.interestMethod(), spec.dayBasis(),
                    config.rounding("interest"));
            if (!tol.rowOk(expected, a.accruedInterest())) {
                out.add(new Finding("L4", key, "미수이자 재계산",
                        "원장 %s · 재계산 %s".formatted(a.accruedInterest(), expected)));
            }

            BigDecimal settled =
                    a.principal().add(moved.getOrDefault(key, BigDecimal.ZERO));
            if (!tol.rowOk(settled, a.balance())) {
                out.add(new Finding("L4", key, "잔액 불변식",
                        "원장 %s · 원금+거래 %s".formatted(a.balance(), settled)));
            }
        }
        return out;
    }

    // ── 네 겹을 차례로 ──────────────────────────────────────────────────

    /** {@code skip}에 든 겹은 죽인다. 돌연변이 탐침이 쓴다. */
    public static List<Finding> run(
            Ledgers l, Tolerance tol, Config config, LocalDate asOf, Set<String> skip) {
        List<Finding> out = new ArrayList<>();
        if (!skip.contains("L1")) {
            out.addAll(l1Counts(l, tol));
        }
        if (!skip.contains("L2")) {
            out.addAll(l2Totals(l, tol));
        }
        if (!skip.contains("L3")) {
            out.addAll(l3Rows(l, tol));
        }
        if (!skip.contains("L4")) {
            out.addAll(l4Recompute(l, tol, config, asOf));
        }
        return out;
    }

    public static List<Finding> run(Ledgers l, Tolerance tol, Config config, LocalDate asOf) {
        return run(l, tol, config, asOf, Set.of());
    }
}
