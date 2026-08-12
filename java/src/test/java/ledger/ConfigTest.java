package ledger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * 두 판이 같은 설정을 읽는지 본다.
 *
 * <p>설정이 갈리면 대조가 조용히 어긋난다. 상품 마스터의 금리가 한 자리만 달라도 L4의
 * 재계산이 통째로 틀리는데, 지적은 「미수이자 재계산」으로 똑같이 나와서 원인이 안
 * 보인다. 그래서 값을 여기에 박아둔다.
 */
class ConfigTest {

    private static final Config CONFIG = Config.load();

    @Test
    @DisplayName("상품 마스터 다섯 종이 파이썬 판과 같은 값이다")
    void productsMatchThePythonSide() {
        assertEquals(5, CONFIG.products().size());

        assertEquals(
                new Config.Product(InterestMethod.SIMPLE, DayBasis.ACT_365, 350),
                CONFIG.product("DP-101"));
        assertEquals(
                new Config.Product(InterestMethod.SIMPLE, DayBasis.ACT_ACT, 385),
                CONFIG.product("DP-102"));
        assertEquals(
                new Config.Product(InterestMethod.COMPOUND, DayBasis.ACT_365, 310),
                CONFIG.product("DP-203"));
        assertEquals(
                new Config.Product(InterestMethod.COMPOUND, DayBasis.ACT_ACT, 420),
                CONFIG.product("DP-204"));
        assertEquals(
                new Config.Product(InterestMethod.SIMPLE, DayBasis.ACT_365, 275),
                CONFIG.product("DP-305"));
    }

    @Test
    @DisplayName("계약이 심어둔 DEP101은 상품 마스터에 없다 — L4가 잡을 몫이다")
    void remappedCodesAreNotInTheMaster() {
        assertNull(CONFIG.product("DEP101"));
        assertNull(CONFIG.product("DEP203"));
        assertNull(CONFIG.product("DEP305"));
    }

    @Test
    @DisplayName("세율과 반올림을 읽는다")
    void readsTaxAndRounding() {
        assertEquals(0, new BigDecimal("0.154").compareTo(CONFIG.withholdingRate(TaxType.NORMAL)));
        assertEquals(
                0, new BigDecimal("0.095").compareTo(CONFIG.withholdingRate(TaxType.PREFERENTIAL)));
        assertEquals(0, BigDecimal.ZERO.compareTo(CONFIG.withholdingRate(TaxType.EXEMPT)));

        assertEquals(RoundingMode.DOWN, CONFIG.rounding("interest"));
        assertEquals(RoundingMode.DOWN, CONFIG.rounding("tax"));
        assertThrows(IllegalArgumentException.class, () -> CONFIG.rounding("없는항목"));
    }

    @Test
    @DisplayName("허용오차 격자가 파일에 적힌 차례대로 온다")
    void toleranceGridKeepsFileOrder() {
        assertEquals(
                List.of("엄격", "총액 1원", "총액 1천원", "상대 0.001%", "상대 0.01%", "상대 0.1%", "건별 ±1원"),
                CONFIG.toleranceGrid());

        assertThrows(IllegalArgumentException.class, () -> CONFIG.tolerance("없는기준"));
    }

    @Test
    @DisplayName("엄격은 1원도 안 봐주고, 총액 1천원은 봐준다")
    void toleranceDecidesWhatCountsAsEqual() {
        BigDecimal a = new BigDecimal("1000000");
        BigDecimal off = new BigDecimal("999999");

        assertFalse(CONFIG.tolerance("엄격").totalOk(a, off));
        assertTrue(CONFIG.tolerance("총액 1원").totalOk(a, off));
        assertTrue(CONFIG.tolerance("총액 1천원").totalOk(a, off));

        // 상대 기준은 폭이 값에 비례한다. 1,000,000의 0.1%면 1,000원까지 봐준다.
        assertTrue(CONFIG.tolerance("상대 0.1%").totalOk(a, new BigDecimal("999500")));
        assertFalse(CONFIG.tolerance("상대 0.1%").totalOk(a, new BigDecimal("998000")));
    }

    @Test
    @DisplayName("자릿수가 달라도 값이 같으면 같다고 본다")
    void toleranceComparesByValueNotScale() {
        // 0과 0.00은 BigDecimal.equals로는 다르다. compareTo를 써야 이게 통과한다.
        assertTrue(Tolerance.strict().rowOk(new BigDecimal("100"), new BigDecimal("100.00")));
        assertTrue(Tolerance.strict().totalOk(new BigDecimal("100"), new BigDecimal("100.00")));
    }
}
