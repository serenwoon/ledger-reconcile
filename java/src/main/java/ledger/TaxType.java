package ledger;

/**
 * 과세 구분.
 *
 * <p>D07(코드매핑) 결함이 건드리는 칸이다. 바뀐 값이 셋 중 하나면 enum도 못 잡고
 * 건별 대조까지 가야 보인다. 셋 밖의 값이면 읽는 순간 걸린다. 같은 결함이 값에
 * 따라 다른 겹에서 잡힌다는 뜻이라, 이 칸 하나가 「타입이 무엇을 막는가」의
 * 답을 반쯤 정한다.
 */
public enum TaxType {
    NORMAL,
    PREFERENTIAL,
    EXEMPT;

    public static TaxType from(String raw) {
        try {
            return valueOf(raw.trim());
        } catch (IllegalArgumentException e) {
            throw new UnknownCodeException("tax_type", raw);
        }
    }
}
