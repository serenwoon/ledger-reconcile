package ledger;

import java.math.BigDecimal;
import java.time.LocalDate;

/**
 * 거래 원장 한 줄. 입금이 양수, 출금이 음수다.
 *
 * <p>{@code amount}의 부호와 {@code txnType}은 짝이 맞아야 하는데 타입으로는 그걸
 * 강제할 수 없다. 둘 다 각자로는 멀쩡한 값이기 때문이다. D04(부호반전)가 그 틈으로
 * 들어오고, 그래서 대조 쪽에서 봐야 한다.
 *
 * <p>기준시각({@code AS_OF}) 뒤에 찍힌 거래는 대상 원장에만 있는 게 정상이다.
 * 그것까지 결함으로 부르면 N03(기준시점)이 오탐으로 올라온다.
 */
public record Txn(
        String txnId,
        String accountId,
        LocalDate postedOn,
        BigDecimal amount,
        TxnType txnType) {

    /** CSV 헤더. 읽고 쓰는 쪽이 이 순서를 따른다. */
    public static final String[] COLUMNS = {
        "txn_id",
        "account_id",
        "posted_on",
        "amount",
        "txn_type",
    };
}
