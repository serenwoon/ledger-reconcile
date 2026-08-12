package ledger;

/**
 * 대조가 낸 지적 하나.
 *
 * <p>신원은 {@code layer|key|kind} 셋뿐이다. {@code detail}은 계약이 아니다.
 * 천 단위 구분이나 화살표는 표시 방식이지 판정이 아니고, 그것까지 맞추라고 하면
 * 두 판이 서로의 서식을 베끼게 된다. 자세한 규칙은
 * {@code fixtures/contract/README.md}에 있다.
 *
 * <p>{@code key}는 계좌번호나 거래번호이고, 집계 겹은 {@code "-"}다.
 *
 * <p>{@code kind}는 한글 문자열이라 철자가 그대로 맞아야 한다. 칸이 어긋난 경우의
 * {@code kind}는 그 칸의 이름인데, <b>CSV 헤더 표기</b>를 쓴다. 자바가
 * {@code accruedInterest}로 읽더라도 지적에는 {@code accrued_interest}로 적는다.
 */
public record Finding(String layer, String key, String kind, String detail) {

    /** 집계 겹처럼 특정 행을 짚지 않는 지적의 키. */
    public static final String NO_KEY = "-";

    public String identity() {
        return layer + "|" + key + "|" + kind;
    }
}
