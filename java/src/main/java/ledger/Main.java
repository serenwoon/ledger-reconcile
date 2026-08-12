package ledger;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;

/**
 * 이 판이 계약을 지키는지 본다. 파이썬 쪽 {@code python -m src.contract verify}와 짝이다.
 *
 * <pre>
 *   ./gradlew verifyContract
 *   ./gradlew run --args="verify --dir ../fixtures/contract"
 * </pre>
 *
 * <p>계약 원장을 <b>파일에서 읽어</b> 돌린다. 생성기를 다시 돌리지 않는다. 파일이
 * 계약이므로 파일을 읽어야 한다.
 *
 * <p>보는 것은 탐지와 산술 두 겹이다. 파이썬 쪽 {@code verify()}가 그 둘을 보므로
 * 같은 판정이 나오도록 맞췄다. 계약에 집계도 들어 있는데 양쪽 CLI가 다 안 본다 —
 * 자바는 {@code ContractTest}가 따로 확인한다.
 *
 * <p>JSON을 손으로 훑는다. 계약 파일은 우리가 쓴 것이고 모양이 고정이라 필요한 자리만
 * 집어낸다. 본문에 JSON 파서를 들이지 않으려는 것이고, 이게 무리해지면 그때
 * 의존성을 받는 편이 낫다.
 */
public final class Main {

    private Main() {}

    private static final Path DEFAULT_DIR = Path.of("..", "fixtures", "contract");

    public static void main(String[] args) {
        String command = args.length > 0 ? args[0] : "verify";
        Path dir = DEFAULT_DIR;
        for (int i = 1; i < args.length - 1; i++) {
            if (args[i].equals("--dir")) {
                dir = Path.of(args[i + 1]);
            }
        }

        if (!command.equals("verify")) {
            System.err.println("쓸 수 있는 명령: verify [--dir <폴더>]");
            System.exit(2);
        }

        List<String> problems = verify(dir);
        for (String p : problems) {
            System.out.println("  " + p);
        }
        System.out.println(problems.isEmpty() ? "계약을 지킨다" : "계약 위반 " + problems.size() + "건");
        System.exit(problems.isEmpty() ? 0 : 1);
    }

    static List<String> verify(Path dir) {
        String json = read(dir.resolve("expected.json"));
        List<String> problems = new ArrayList<>();

        Config config = Config.load();
        LocalDate asOf = LocalDate.parse(param(json, "as_of"));
        Tolerance tol = config.tolerance(param(json, "tolerance"));

        Recon.Ledgers ledgers = new Recon.Ledgers(
                Csv.accounts(dir.resolve("source_accounts.csv")).rows(),
                Csv.txns(dir.resolve("source_txns.csv")).rows(),
                Csv.accounts(dir.resolve("target_accounts.csv")).rows(),
                Csv.txns(dir.resolve("target_txns.csv")).rows());

        Set<String> got = Recon.run(ledgers, tol, config, asOf).stream()
                .map(Finding::identity)
                .collect(Collectors.toCollection(TreeSet::new));
        Set<String> want = new TreeSet<>(stringArray(json, "findings"));

        for (String k : want) {
            if (!got.contains(k)) {
                problems.add("기대했는데 안 나옴: " + k);
            }
        }
        for (String k : got) {
            if (!want.contains(k)) {
                problems.add("기대에 없는데 나옴: " + k);
            }
        }

        for (Map<String, String> row : arithmetic(json)) {
            BigDecimal expected = Interest.grossInterest(
                    new BigDecimal(row.get("principal")),
                    Integer.parseInt(row.get("rate_bp")),
                    LocalDate.parse(row.get("opened_on")),
                    LocalDate.parse(row.get("as_of")),
                    InterestMethod.from(row.get("interest_method")),
                    DayBasis.from(row.get("day_basis")),
                    config.rounding("interest"));
            String wanted = row.get("gross_interest");
            if (!expected.toString().equals(wanted)) {
                problems.add("이자 어긋남: %s·%sbp·%s 기대 %s · 실측 %s".formatted(
                        row.get("principal"), row.get("rate_bp"),
                        row.get("interest_method"), wanted, expected));
            }
        }

        checkTotals(problems, json, "source", ledgers.sourceAccounts(), ledgers.sourceTxns());
        checkTotals(problems, json, "target", ledgers.targetAccounts(), ledgers.targetTxns());

        return problems;
    }

    private static void checkTotals(
            List<String> problems, String json, String side, List<Account> acc, List<Txn> txn) {
        Map<String, String> want = totals(json, side);
        Map<String, String> got = new LinkedHashMap<>();
        got.put("잔액", sum(acc, Account::balance));
        got.put("미수이자", sum(acc, Account::accruedInterest));
        got.put("거래액", sum(txn, Txn::amount));

        want.forEach((label, wanted) -> {
            if (!wanted.equals(got.get(label))) {
                problems.add("합계 어긋남: %s %s 기대 %s · 실측 %s"
                        .formatted(side, label, wanted, got.get(label)));
            }
        });
    }

    private static <T> String sum(List<T> rows, java.util.function.Function<T, BigDecimal> get) {
        BigDecimal acc = BigDecimal.ZERO;
        for (T row : rows) {
            acc = acc.add(get.apply(row));
        }
        return acc.toPlainString();
    }

    // ── 계약 파일에서 필요한 자리만 집는다 ──────────────────────────────

    private static String read(Path path) {
        try {
            return Files.readString(path, StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new UncheckedIOException("계약을 못 읽었다: " + path, e);
        }
    }

    /** {@code "params"} 안의 값 하나. */
    private static String param(String json, String key) {
        int start = json.indexOf("\"params\"");
        if (start < 0) {
            throw new IllegalStateException("계약에 params가 없다");
        }
        int end = json.indexOf('}', start);
        return field(json.substring(start, end), key);
    }

    private static String field(String scope, String key) {
        String needle = "\"" + key + "\"";
        int at = scope.indexOf(needle);
        if (at < 0) {
            throw new IllegalStateException("계약에 " + key + "가 없다");
        }
        int colon = scope.indexOf(':', at + needle.length());
        int i = colon + 1;
        while (i < scope.length() && Character.isWhitespace(scope.charAt(i))) {
            i++;
        }
        if (scope.charAt(i) == '"') {
            return scope.substring(i + 1, scope.indexOf('"', i + 1));
        }
        int j = i;
        while (j < scope.length() && ",}\n".indexOf(scope.charAt(j)) < 0) {
            j++;
        }
        return scope.substring(i, j).trim();
    }

    /** {@code "findings": [ "...", ... ]}. */
    private static List<String> stringArray(String json, String key) {
        int at = json.indexOf("\"" + key + "\"");
        int open = json.indexOf('[', at);
        int close = json.indexOf(']', open);
        List<String> out = new ArrayList<>();
        int i = open;
        while (true) {
            int quote = json.indexOf('"', i + 1);
            if (quote < 0 || quote > close) {
                break;
            }
            int end = json.indexOf('"', quote + 1);
            out.add(json.substring(quote + 1, end));
            i = end;
        }
        return out;
    }

    /**
     * {@code "totals": { "source": {...}, "target": {...} }}.
     *
     * <p>안쪽 객체에 중괄호가 더 없어서 첫 {@code &#125;}까지가 그 편의 범위다.
     */
    private static Map<String, String> totals(String json, String side) {
        int at = json.indexOf("\"totals\"");
        if (at < 0) {
            throw new IllegalStateException("계약에 totals가 없다");
        }
        int sideAt = json.indexOf("\"" + side + "\"", at);
        int open = json.indexOf('{', sideAt);
        String scope = json.substring(open, json.indexOf('}', open));

        Map<String, String> out = new LinkedHashMap<>();
        for (String label : new String[] {"잔액", "미수이자", "거래액"}) {
            out.put(label, field(scope, label));
        }
        return out;
    }

    /** {@code "arithmetic": [ { ... }, ... ]}. 칸 이름이 고정이라 하나씩 집는다. */
    private static List<Map<String, String>> arithmetic(String json) {
        String[] keys = {
            "principal", "rate_bp", "opened_on", "as_of", "interest_method",
            "day_basis", "gross_interest",
        };
        int at = json.indexOf("\"arithmetic\"");
        int close = json.indexOf(']', at);
        List<Map<String, String>> out = new ArrayList<>();
        int i = json.indexOf('{', at);
        while (i > 0 && i < close) {
            int end = json.indexOf('}', i);
            String scope = json.substring(i, end);
            Map<String, String> row = new LinkedHashMap<>();
            for (String k : keys) {
                row.put(k, field(scope, k));
            }
            out.add(row);
            i = json.indexOf('{', end);
        }
        return out;
    }
}
