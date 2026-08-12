package ledger;

/**
 * 거래 구분.
 *
 * <p>부호와 짝이 맞아야 한다. 입금이 양수, 출금이 음수다. 그런데 이 짝을 enum이
 * 강제하지는 못한다. D04(부호반전)가 정확히 그 틈으로 들어오는 결함이라,
 * 짝이 맞는지는 대조 쪽에서 봐야 한다.
 */
public enum TxnType {
    DEPOSIT,
    WITHDRAW;

    public static TxnType from(String raw) {
        try {
            return valueOf(raw.trim());
        } catch (IllegalArgumentException e) {
            throw new UnknownCodeException("txn_type", raw);
        }
    }
}
