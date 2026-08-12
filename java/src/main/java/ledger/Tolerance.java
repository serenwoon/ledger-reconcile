package ledger;

import java.math.BigDecimal;

/**
 * 허용오차. 어디까지를 같다고 볼 것인가.
 *
 * <p>값 하나를 고르지 않고 격자로 둔다. 실무 관행값을 모르고, 알아내도 조직마다
 * 다를 값이다. 하나만 쓰면 그 숫자가 기준에 얼마나 민감한지 읽는 사람이 알 수 없다.
 *
 * <p>비교는 전부 {@code compareTo}다. {@code BigDecimal.equals}는 자릿수까지 보기
 * 때문에 {@code 0}과 {@code 0.00}이 다르다고 나온다.
 */
public record Tolerance(BigDecimal totalAbs, BigDecimal totalRel, BigDecimal rowAbs) {

    /** 어긋남을 하나도 봐주지 않는 기준. */
    public static Tolerance strict() {
        return new Tolerance(BigDecimal.ZERO, BigDecimal.ZERO, BigDecimal.ZERO);
    }

    /** 합계끼리. 절대 폭이나 상대 폭 가운데 하나만 통과해도 같다고 본다. */
    public boolean totalOk(BigDecimal a, BigDecimal b) {
        BigDecimal gap = a.subtract(b).abs();
        return gap.compareTo(totalAbs) <= 0 || gap.compareTo(a.abs().multiply(totalRel)) <= 0;
    }

    /** 건별. 여기는 절대 폭만 본다. */
    public boolean rowOk(BigDecimal a, BigDecimal b) {
        return a.subtract(b).abs().compareTo(rowAbs) <= 0;
    }
}
