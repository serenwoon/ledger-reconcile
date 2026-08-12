package ledger;

/**
 * 원장에 든 코드가 이 판이 아는 값이 아닐 때 던진다.
 *
 * <p>파이썬 판에서 이 상황은 L4까지 가서야 「모르는 상품」으로 잡힌다. 자바는
 * 칸을 enum으로 두는 순간 CSV를 읽다가 알게 된다. 검출이 더 많아지는 게 아니라
 * 더 일찍 일어나는 것이고, 그 자리가 얼마나 앞당겨지는지가 이 판에서 재려는 것
 * 가운데 하나다.
 *
 * <p>터뜨릴지 Finding으로 남길지는 CSV를 읽는 쪽이 정한다. 여기서는 거부만 하고,
 * 어느 칸의 어떤 값이 걸렸는지를 정확히 들고 있는다.
 */
public class UnknownCodeException extends RuntimeException {

    private final String field;
    private final String value;

    public UnknownCodeException(String field, String value) {
        super("모르는 코드 — " + field + "=" + value);
        this.field = field;
        this.value = value;
    }

    public String field() {
        return field;
    }

    public String value() {
        return value;
    }
}
