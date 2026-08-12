package ledger;

/** 이자 일수 기준. ACT_ACT는 윤년이면 366으로 나눈다. */
public enum DayBasis {
    ACT_365,
    ACT_ACT;

    public static DayBasis from(String raw) {
        try {
            return valueOf(raw.trim());
        } catch (IllegalArgumentException e) {
            throw new UnknownCodeException("day_basis", raw);
        }
    }
}
