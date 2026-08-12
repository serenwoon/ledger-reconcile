package ledger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.math.BigDecimal;
import java.time.LocalDate;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * 원장 칸의 계약을 붙든다.
 *
 * <p>여기서 재는 것은 기능이 아니라 두 판이 어긋날 수 있는 자리다. CSV 헤더가
 * 갈라지면 같은 파일을 못 읽고, 금액 비교가 갈라지면 같은 입력에서 다른 Finding이
 * 나온다. 둘 다 조용히 어긋나는 종류라 시험으로 박아둔다.
 */
class RecordsTest {

    private static Account account(BigDecimal balance) {
        return new Account(
                "A000000000",
                "C000002930",
                "DP-101",
                LocalDate.of(2026, 1, 14),
                LocalDate.of(2027, 1, 14),
                new BigDecimal("50300000"),
                350,
                InterestMethod.SIMPLE,
                DayBasis.ACT_365,
                TaxType.EXEMPT,
                balance,
                new BigDecimal("805489"));
    }

    @Test
    @DisplayName("CSV 헤더는 파이썬 판이 쓰는 것과 글자까지 같다")
    void columnsMatchTheWrittenHeader() {
        assertEquals(
                "account_id,customer_id,product_code,opened_on,matures_on,principal,"
                        + "rate_bp,interest_method,day_basis,tax_type,balance,accrued_interest",
                String.join(",", Account.COLUMNS));
        assertEquals("txn_id,account_id,posted_on,amount,txn_type", String.join(",", Txn.COLUMNS));
    }

    @Test
    @DisplayName("금액은 자릿수가 다르면 record가 다르다고 본다 — 파이썬과 갈리는 자리")
    void recordEqualityIsScaleSensitiveUnlikePython() {
        Account plain = account(new BigDecimal("45652000"));
        Account padded = account(new BigDecimal("45652000.00"));

        // record의 equals는 BigDecimal.equals를 부르고, 그건 자릿수까지 본다.
        // 파이썬 Decimal("45652000") == Decimal("45652000.00")은 참이다.
        assertNotEquals(plain, padded);

        // 값으로는 같다. 금액을 견줄 때 compareTo를 쓰는 이유가 이것이다.
        assertEquals(0, plain.balance().compareTo(padded.balance()));
    }

    @Test
    @DisplayName("아는 코드는 같은 상수로 돌아온다")
    void knownCodesParse() {
        assertSame(InterestMethod.COMPOUND, InterestMethod.from("COMPOUND"));
        assertSame(DayBasis.ACT_ACT, DayBasis.from("ACT_ACT"));
        assertSame(TaxType.PREFERENTIAL, TaxType.from("PREFERENTIAL"));
        assertSame(TxnType.WITHDRAW, TxnType.from(" WITHDRAW "));
    }

    @Test
    @DisplayName("모르는 코드는 읽는 자리에서 걸리고, 어느 칸인지 말한다")
    void unknownCodesAreRejectedAtParseTime() {
        UnknownCodeException e =
                assertThrows(UnknownCodeException.class, () -> TaxType.from("SPECIAL"));

        assertEquals("tax_type", e.field());
        assertEquals("SPECIAL", e.value());
    }
}
