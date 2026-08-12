package ledger;

import java.math.BigDecimal;
import java.math.MathContext;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.Year;
import java.time.temporal.ChronoUnit;

/**
 * 이자 계산. 원장이 주장하는 값을 믿지 않고 규칙으로 다시 셈하는 자리다.
 *
 * <p>여기는 순수 계산만 한다. 상품 마스터와 세율을 파일에서 읽는 일은 넣지 않았다.
 * 계약이 못 박은 산술 여덟 건이 값을 전부 인자로 넘기고, 설정을 읽는 쪽은 JSON을
 * 어떻게 다룰지부터 정해야 해서 그 결정을 여기까지 끌고 오지 않으려는 것이다.
 *
 * <h2>나눗셈 정밀도</h2>
 *
 * <p>두 판이 갈리는 자리다. {@code rate_bp / 10000}은 나누어떨어지지만 복리의
 * {@code rate / 12}는 안 떨어진다. 350bp면 {@code 0.0029166...}이 끝없이 이어진다.
 *
 * <p>파이썬 {@code Decimal}은 기본 문맥이 유효숫자 스물여덟 자리에 HALF_EVEN이라
 * 알아서 자른다. 자바 {@code BigDecimal}은 정밀도를 안 주면 {@code ArithmeticException}을
 * 던지니 어차피 무언가를 골라야 한다. {@code MathContext.DECIMAL128}은 서른네
 * 자리라 계약과 다르므로 쓰지 않는다.
 *
 * <p>곱셈에는 문맥을 주지 않는다. 계약이 못 박은 것은 나눗셈이고, 자바 곱셈은
 * 문맥 없이 정확하게 계산된다. 파이썬 쪽은 스물여덟 자리로 자르지만 그 차이는
 * 소수점 스무 자리 아래에서 생겨서 원 단위 결과를 바꾸지 못한다. 바꾸는지는
 * {@code InterestTest}가 계약의 여덟 건으로 확인한다.
 */
public final class Interest {

    private Interest() {}

    /** 계약이 못 박은 나눗셈 정밀도. */
    public static final MathContext MC = new MathContext(28, RoundingMode.HALF_EVEN);

    private static final BigDecimal BASIS_POINT = new BigDecimal(10000);
    private static final BigDecimal MONTHS_IN_YEAR = new BigDecimal(12);
    private static final BigDecimal DAYS_365 = new BigDecimal(365);
    private static final BigDecimal DAYS_366 = new BigDecimal(366);

    /**
     * 설정 파일의 반올림 이름을 자바 것으로 옮긴다.
     *
     * <p>{@code FLOOR}가 {@link RoundingMode#FLOOR}가 아니라 {@link RoundingMode#DOWN}인
     * 것에 주의한다. 파이썬 쪽 이름이 FLOOR일 뿐 하는 일은 0 쪽으로 버리는 것이다.
     * 이자는 늘 양수라 이 표본에서는 둘이 같지만, 음수가 들어오면 갈린다.
     */
    public static RoundingMode rounding(String name) {
        return switch (name) {
            case "FLOOR" -> RoundingMode.DOWN;
            case "HALF_UP" -> RoundingMode.HALF_UP;
            default -> throw new IllegalArgumentException("모르는 반올림: " + name);
        };
    }

    /** 분모. ACT_ACT는 윤년에만 366이 되므로 그 해에만 결과가 갈린다. */
    public static BigDecimal basisDays(DayBasis basis, LocalDate on) {
        return switch (basis) {
            case ACT_365 -> DAYS_365;
            case ACT_ACT -> Year.isLeap(on.getYear()) ? DAYS_366 : DAYS_365;
        };
    }

    /** 세전 이자. 원 미만 처리 방식이 {@code rounding}으로 갈린다. */
    public static BigDecimal grossInterest(
            BigDecimal principal,
            int rateBp,
            LocalDate openedOn,
            LocalDate asOf,
            InterestMethod method,
            DayBasis basis,
            RoundingMode rounding) {

        long days = ChronoUnit.DAYS.between(openedOn, asOf);
        if (days <= 0) {
            return BigDecimal.ZERO;
        }

        BigDecimal rate = new BigDecimal(rateBp).divide(BASIS_POINT, MC);
        BigDecimal raw;

        if (method == InterestMethod.SIMPLE) {
            raw = principal
                    .multiply(rate)
                    .multiply(BigDecimal.valueOf(days))
                    .divide(basisDays(basis, asOf), MC);
        } else {
            // 월단위 복리. 개월 수는 경과일을 30으로 나눠 정수로 본다.
            int months = (int) (days / 30);
            BigDecimal monthly = rate.divide(MONTHS_IN_YEAR, MC);
            BigDecimal grown = BigDecimal.ONE.add(monthly).pow(months, MC);
            raw = principal.multiply(grown.subtract(BigDecimal.ONE));
        }

        return raw.setScale(0, rounding);
    }

    /** 기본값은 설정 파일의 {@code rounding.interest}와 같은 FLOOR다. */
    public static BigDecimal grossInterest(
            BigDecimal principal,
            int rateBp,
            LocalDate openedOn,
            LocalDate asOf,
            InterestMethod method,
            DayBasis basis) {
        return grossInterest(principal, rateBp, openedOn, asOf, method, basis, RoundingMode.DOWN);
    }

    /** 원천징수. 세율과 반올림은 부르는 쪽이 설정에서 읽어 넘긴다. */
    public static BigDecimal withheld(BigDecimal gross, BigDecimal rate, RoundingMode rounding) {
        return gross.multiply(rate).setScale(0, rounding);
    }
}
