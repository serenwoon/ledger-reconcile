package ledger;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

/**
 * 원장 CSV를 읽는다. UTF-8, 헤더 한 줄, 칸 순서는 헤더 그대로다.
 *
 * <h2>모르는 코드를 만나면</h2>
 *
 * <p>파이썬 판은 코드 칸을 문자열로 들고 있어서 무슨 값이 오든 일단 읽는다. 모르는
 * 상품코드는 L4까지 가서야 「모르는 상품」으로 잡힌다.
 *
 * <p>자바는 그 칸을 enum으로 뒀으니 읽는 자리에서 이미 안다. 그 앎을 어떻게 쓸지가
 * 이 판의 설계 결정이고, 여기서는 <b>L0 지적으로 남기고 읽기를 계속한다</b>.
 * 터뜨리면 코드 하나 때문에 대조 자체를 못 하게 되고, 그러면 파이썬 판과 견줄 수가
 * 없다. 검출이 더 많아지는 게 아니라 <b>더 일찍</b> 일어나는 것이므로, 재려는 것도
 * 그 자리가 얼마나 앞당겨지는가다.
 *
 * <p>행은 버리지 않는다. 버리면 그 행이 통째로 사라져서 L1 건수가 어긋나고 L3에
 * 누락이 줄줄이 뜬다. 결함 하나가 오탐 여럿을 낳는 것이라, 못 읽은 칸만 {@code null}로
 * 두고 나머지는 그대로 싣는다. {@code null}은 뒤 겹에서 어느 값과도 같지 않으므로,
 * 파이썬이 알 수 없는 문자열을 들고 비교하는 것과 결과가 같아진다.
 *
 * <h2>계약에서는 발화하지 않는다</h2>
 *
 * <p>계약 픽스처의 enum 네 칸은 전부 유효한 값이다. 거기서 어긋나는 것은
 * {@code product_code}인데 그 칸은 값 집합을 상품 마스터가 정해서 enum으로 만들 수
 * 없다. <b>타입이 앞당길 수 있는 것은 닫힌 집합뿐인데 실제 결함은 열린 집합에서
 * 났다.</b> 그래서 이 겹은 계약에서 지적을 한 건도 내지 않는다.
 */
public final class Csv {

    private Csv() {}

    /** 읽어낸 행과, 읽으면서 생긴 L0 지적. */
    public record Result<T>(List<T> rows, List<Finding> findings) {}

    private static final String LAYER = "L0";

    public static Result<Account> accounts(Path path) {
        List<String[]> body = read(path, Account.COLUMNS);
        List<Account> rows = new ArrayList<>(body.size());
        List<Finding> findings = new ArrayList<>();

        for (String[] c : body) {
            String key = c[0];
            rows.add(new Account(
                    c[0],
                    c[1],
                    c[2],
                    LocalDate.parse(c[3]),
                    LocalDate.parse(c[4]),
                    new BigDecimal(c[5]),
                    Integer.parseInt(c[6]),
                    code(findings, key, "interest_method", c[7], InterestMethod::from),
                    code(findings, key, "day_basis", c[8], DayBasis::from),
                    code(findings, key, "tax_type", c[9], TaxType::from),
                    new BigDecimal(c[10]),
                    new BigDecimal(c[11])));
        }
        return new Result<>(rows, findings);
    }

    public static Result<Txn> txns(Path path) {
        List<String[]> body = read(path, Txn.COLUMNS);
        List<Txn> rows = new ArrayList<>(body.size());
        List<Finding> findings = new ArrayList<>();

        for (String[] c : body) {
            String key = c[0];
            rows.add(new Txn(
                    c[0],
                    c[1],
                    LocalDate.parse(c[2]),
                    new BigDecimal(c[3]),
                    code(findings, key, "txn_type", c[4], TxnType::from)));
        }
        return new Result<>(rows, findings);
    }

    /**
     * 코드 칸 하나를 읽는다. 모르는 값이면 L0 지적을 남기고 {@code null}을 돌려준다.
     *
     * <p>지적의 {@code kind}는 칸 이름이다. L3가 어긋난 칸을 그렇게 부르니 같은 관례를
     * 쓴다. 원문 값은 {@code detail}에 남는데 그건 계약이 아니라 사람이 읽을 자리다.
     */
    private static <E> E code(
            List<Finding> findings,
            String key,
            String field,
            String raw,
            java.util.function.Function<String, E> parser) {
        try {
            return parser.apply(raw);
        } catch (UnknownCodeException e) {
            findings.add(new Finding(LAYER, key, field, "모르는 코드 " + raw));
            return null;
        }
    }

    /**
     * 헤더를 확인하고 본문을 칸으로 쪼개 돌려준다.
     *
     * <p>{@link Config}도 이걸 쓴다. 설정이 CSV로 옮겨왔고 헤더를 확인하는 규칙은
     * 원장이든 설정이든 같아야 하기 때문이다.
     */
    static List<String[]> read(Path path, String[] columns) {
        List<String> lines;
        try {
            lines = Files.readAllLines(path, StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new UncheckedIOException("원장을 못 읽었다: " + path, e);
        }
        if (lines.isEmpty()) {
            throw new IllegalArgumentException("빈 파일이다: " + path);
        }

        String want = String.join(",", columns);
        String got = lines.get(0).replace("﻿", "").trim();
        if (!want.equals(got)) {
            // 헤더가 다르면 칸을 잘못 읽는다. 데이터 결함이 아니라 구조 문제라
            // 지적으로 남기지 않고 여기서 멈춘다.
            throw new IllegalArgumentException(
                    "헤더가 계약과 다르다: " + path + "\n  기대 " + want + "\n  실제 " + got);
        }

        List<String[]> body = new ArrayList<>(lines.size() - 1);
        for (int i = 1; i < lines.size(); i++) {
            String line = lines.get(i);
            if (line.isBlank()) {
                continue;
            }
            // 인용부호 없는 단순 CSV다. 값이 식별자·날짜·정수·코드뿐이라 쉼표가
            // 값 안에 들어올 일이 없다. 그 전제가 깨지면 여기서 조용히 틀린다.
            String[] cells = line.split(",", -1);
            if (cells.length != columns.length) {
                throw new IllegalArgumentException(
                        path + " " + (i + 1) + "줄: 칸이 " + cells.length + "개다. "
                                + columns.length + "개여야 한다");
            }
            body.add(cells);
        }
        return body;
    }
}
