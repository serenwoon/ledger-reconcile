package ledger;

import java.math.BigDecimal;
import java.time.LocalDate;

/**
 * 계좌 원장 한 줄. 파이썬 판 {@code schema.Account}와 칸이 같다.
 *
 * <p>두 판이 같은 CSV를 읽고 같은 Finding을 내야 비교가 성립하므로 칸의 이름과
 * 순서를 임의로 바꾸지 않는다. 바꿔야 하면 양쪽을 같이 바꾼다.
 *
 * <p>금액은 {@link BigDecimal}이다. {@code double}을 쓰면 계산기가 스스로 반올림
 * 오차를 만들어내고, 그러면 우리가 심은 반올림 결함과 구분되지 않는다. 재려는
 * 것이 계산 오차인데 도구가 오차를 보태면 측정 자체가 무의미해진다. 금리를
 * basis point 정수로 두는 것도 같은 이유다. 3.5%가 350이다.
 *
 * <p>{@code accruedInterest}는 원장이 주장하는 값이다. L4는 이 값을 믿지 않고
 * 상품 마스터로 다시 셈해서 견준다.
 *
 * <p>주의할 것이 하나 있다. record가 만들어주는 {@code equals}는 칸마다
 * {@code Objects.equals}를 부르고, {@code BigDecimal.equals}는 자릿수까지 본다.
 * 파이썬 {@code Decimal}은 값만 보므로 {@code 100}과 {@code 100.00}이 같지만
 * 여기서는 다르다. 금액을 견줄 때는 {@code compareTo}를 쓴다. 이 차이를
 * {@code RecordsTest}가 붙들고 있다.
 */
public record Account(
        String accountId,
        String customerId,
        String productCode,
        LocalDate openedOn,
        LocalDate maturesOn,
        BigDecimal principal,
        int rateBp,
        InterestMethod interestMethod,
        DayBasis dayBasis,
        TaxType taxType,
        BigDecimal balance,
        BigDecimal accruedInterest) {

    /** CSV 헤더. 읽고 쓰는 쪽이 이 순서를 따른다. */
    public static final String[] COLUMNS = {
        "account_id",
        "customer_id",
        "product_code",
        "opened_on",
        "matures_on",
        "principal",
        "rate_bp",
        "interest_method",
        "day_basis",
        "tax_type",
        "balance",
        "accrued_interest",
    };
}
