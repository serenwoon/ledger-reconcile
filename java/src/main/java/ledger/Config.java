package ledger;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 상품 마스터와 세율과 허용오차. 계산 규칙의 원천이다.
 *
 * <p>원장 행에도 같은 값이 들어가지만 L4는 행을 믿지 않고 여기를 본다. 둘이 어긋나면
 * 그게 결함이다.
 *
 * <p>설정은 CSV다. 원래 JSON이었는데 판이 둘이고 자바 표준 라이브러리에 JSON 파서가
 * 없어서, 설정을 읽자고 의존성을 받거나 파서를 손으로 짜야 했다. 이 저장소가 하려는
 * 일이 조용한 버그를 없애는 것인데 파서를 직접 짜는 건 그 반대라, 애초에 표였던
 * 것을 표로 두기로 했다. 사연은 {@code config/README.md}에 있다.
 *
 * <p>읽는 순간 통째로 담아둔다. 파일이 작고, 한 번 읽은 뒤에 파일이 바뀌어도 같은
 * 대조 안에서는 같은 규칙을 봐야 하기 때문이다.
 */
public final class Config {

    /** 상품 하나의 계산 규칙. */
    public record Product(InterestMethod interestMethod, DayBasis dayBasis, int rateBp) {}

    private static final String[] PRODUCT_COLUMNS = {
        "product_code", "interest_method", "day_basis", "rate_bp",
    };
    private static final String[] TAX_COLUMNS = {"tax_type", "withholding_rate"};
    private static final String[] ROUNDING_COLUMNS = {"what", "mode"};
    private static final String[] TOLERANCE_COLUMNS = {
        "name", "total_abs", "total_rel", "row_abs",
    };

    /**
     * 기본 설정 폴더. 자바 판은 {@code java/}에서 돌아가고 설정은 그 위에 있다.
     *
     * <p>작업 폴더에 기대는 방식이라 다른 데서 부르면 어긋난다. 그럴 때는 폴더를
     * 직접 넘긴다.
     */
    public static final Path DEFAULT_DIR = Path.of("..", "config");

    private final Map<String, Product> products;
    private final Map<TaxType, BigDecimal> withholding;
    private final Map<String, RoundingMode> rounding;
    private final Map<String, Tolerance> tolerances;

    public Config(Path dir) {
        Map<String, Product> p = new LinkedHashMap<>();
        for (String[] c : Csv.read(dir.resolve("products.csv"), PRODUCT_COLUMNS)) {
            p.put(c[0], new Product(
                    InterestMethod.from(c[1]), DayBasis.from(c[2]), Integer.parseInt(c[3])));
        }
        this.products = Map.copyOf(p);

        Map<TaxType, BigDecimal> w = new LinkedHashMap<>();
        for (String[] c : Csv.read(dir.resolve("tax.csv"), TAX_COLUMNS)) {
            w.put(TaxType.from(c[0]), new BigDecimal(c[1]));
        }
        this.withholding = Map.copyOf(w);

        Map<String, RoundingMode> r = new LinkedHashMap<>();
        for (String[] c : Csv.read(dir.resolve("rounding.csv"), ROUNDING_COLUMNS)) {
            r.put(c[0], Interest.rounding(c[1]));
        }
        this.rounding = Map.copyOf(r);

        // 격자는 순서가 있다. 파일에 적힌 차례대로 촘촘한 것부터 느슨한 것으로
        // 가고, 어디서 결함이 묻히기 시작하는지를 그 차례로 읽는다.
        Map<String, Tolerance> t = new LinkedHashMap<>();
        for (String[] c : Csv.read(dir.resolve("tolerance.csv"), TOLERANCE_COLUMNS)) {
            t.put(c[0], new Tolerance(
                    new BigDecimal(c[1]), new BigDecimal(c[2]), new BigDecimal(c[3])));
        }
        this.tolerances = java.util.Collections.unmodifiableMap(t);
    }

    public static Config load() {
        return new Config(DEFAULT_DIR);
    }

    /** 모르는 상품코드면 {@code null}이다. 그 판정은 L4가 한다. */
    public Product product(String code) {
        return products.get(code);
    }

    public Map<String, Product> products() {
        return products;
    }

    public BigDecimal withholdingRate(TaxType type) {
        return withholding.get(type);
    }

    /** {@code interest} 또는 {@code tax}. */
    public RoundingMode rounding(String what) {
        RoundingMode mode = rounding.get(what);
        if (mode == null) {
            throw new IllegalArgumentException("설정에 없는 반올림 항목: " + what);
        }
        return mode;
    }

    public Tolerance tolerance(String name) {
        Tolerance tol = tolerances.get(name);
        if (tol == null) {
            throw new IllegalArgumentException("설정에 없는 허용오차: " + name);
        }
        return tol;
    }

    /** 격자의 이름을 파일에 적힌 차례대로. */
    public List<String> toleranceGrid() {
        return List.copyOf(tolerances.keySet());
    }
}
