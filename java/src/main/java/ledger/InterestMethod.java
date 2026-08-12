package ledger;

/** 이자 계산 방식. 파이썬 판에서는 문자열 칸이다. */
public enum InterestMethod {
    SIMPLE,
    COMPOUND;

    public static InterestMethod from(String raw) {
        try {
            return valueOf(raw.trim());
        } catch (IllegalArgumentException e) {
            throw new UnknownCodeException("interest_method", raw);
        }
    }
}
