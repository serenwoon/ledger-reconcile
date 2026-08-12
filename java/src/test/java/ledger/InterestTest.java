package ledger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * 계약이 못 박은 산술을 그대로 재현하는지 본다.
 *
 * <p>기대값을 여기 베껴 적지 않고 {@code expected.json}에서 읽는다. 베껴 적으면
 * 계약이 바뀌어도 이 시험은 초록불이라, 계약이 계약 노릇을 못 한다.
 *
 * <p>탐지만 고정하면 이자를 틀리게 셈해도 계약을 통과한다. 값이 얼마든 「원장이
 * 주장하는 값과 다르다」는 사실은 그대로여서 지적이 똑같이 나오기 때문이다.
 * 그래서 계약이 산술을 따로 못 박았고, 이 시험이 그 겹이다.
 */
class InterestTest {

    private static final Path CONTRACT = Path.of("..", "fixtures", "contract");

    private record Case(
            BigDecimal principal,
            int rateBp,
            LocalDate openedOn,
            LocalDate asOf,
            InterestMethod method,
            DayBasis basis,
            String expected) {}

    private static List<Case> contractCases() throws IOException {
        JsonNode doc = new ObjectMapper().readTree(CONTRACT.resolve("expected.json").toFile());
        List<Case> out = new ArrayList<>();
        for (JsonNode row : doc.get("arithmetic")) {
            out.add(new Case(
                    new BigDecimal(row.get("principal").asText()),
                    row.get("rate_bp").asInt(),
                    LocalDate.parse(row.get("opened_on").asText()),
                    LocalDate.parse(row.get("as_of").asText()),
                    InterestMethod.from(row.get("interest_method").asText()),
                    DayBasis.from(row.get("day_basis").asText()),
                    row.get("gross_interest").asText()));
        }
        return out;
    }

    @Test
    @DisplayName("계약의 산술 여덟 건을 글자까지 그대로 낸다")
    void reproducesEveryContractCase() throws IOException {
        List<Case> cases = contractCases();
        assertTrue(cases.size() >= 8, "계약에 산술 표본이 줄었다: " + cases.size());

        for (Case c : cases) {
            BigDecimal got =
                    Interest.grossInterest(
                            c.principal(), c.rateBp(), c.openedOn(), c.asOf(), c.method(), c.basis());

            assertEquals(
                    c.expected(),
                    got.toString(),
                    () -> "%s·%dbp·%s·%s %s~%s"
                            .formatted(
                                    c.principal(), c.rateBp(), c.method(), c.basis(),
                                    c.openedOn(), c.asOf()));
        }
    }

    @Test
    @DisplayName("윤년이면 분모가 366이 되고, 그 해에만 갈린다")
    void leapYearsChangeTheDenominator() {
        assertEquals(
                new BigDecimal(366),
                Interest.basisDays(DayBasis.ACT_ACT, LocalDate.of(2024, 6, 30)));
        assertEquals(
                new BigDecimal(365),
                Interest.basisDays(DayBasis.ACT_ACT, LocalDate.of(2025, 6, 30)));

        // ACT_365는 해와 무관하게 365다.
        assertEquals(
                new BigDecimal(365),
                Interest.basisDays(DayBasis.ACT_365, LocalDate.of(2024, 6, 30)));
    }

    @Test
    @DisplayName("기간이 없거나 거꾸로면 이자가 0이다")
    void noDaysMeansNoInterest() {
        LocalDate day = LocalDate.of(2026, 6, 30);

        assertEquals(
                "0",
                Interest.grossInterest(
                                new BigDecimal("100000"), 275, day, day,
                                InterestMethod.SIMPLE, DayBasis.ACT_365)
                        .toString());

        assertEquals(
                "0",
                Interest.grossInterest(
                                new BigDecimal("100000"), 275, day, day.minusDays(10),
                                InterestMethod.SIMPLE, DayBasis.ACT_365)
                        .toString());
    }

    @Test
    @DisplayName("설정의 FLOOR는 자바의 FLOOR가 아니라 DOWN이다")
    void configFloorMeansTruncateTowardZero() {
        assertEquals(RoundingMode.DOWN, Interest.rounding("FLOOR"));
        assertEquals(RoundingMode.HALF_UP, Interest.rounding("HALF_UP"));
        assertThrows(IllegalArgumentException.class, () -> Interest.rounding("CEILING"));
    }

    @Test
    @DisplayName("원천징수는 세율을 곱하고 원 단위로 버린다")
    void withholdingTruncatesToWon() {
        // 9589 × 0.154 = 1476.706 → 1476
        assertEquals(
                "1476",
                Interest.withheld(
                                new BigDecimal("9589"), new BigDecimal("0.154"), RoundingMode.DOWN)
                        .toString());

        // 비과세는 0이다.
        assertEquals(
                "0",
                Interest.withheld(
                                new BigDecimal("9589"), new BigDecimal("0.000"), RoundingMode.DOWN)
                        .toString());
    }
}
