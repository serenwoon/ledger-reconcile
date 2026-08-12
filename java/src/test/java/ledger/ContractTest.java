package ledger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * 계약을 지키는지 본다. 이 판의 존재 이유가 걸린 시험이다.
 *
 * <p>혼자 만든 검사기는 자기가 맞다고 믿는 것만 검사한다. 독립 구현이 하나 더 있으면
 * 그 믿음이 시험대에 오르는데, 둘이 같은 답을 낸다는 걸 말로 맞추면 어긋난다. 그래서
 * 원장 한 쌍과 나와야 할 답이 {@code fixtures/contract/}에 얼려 있고, 여기서는 그
 * 파일을 읽어 돌린다.
 *
 * <p>생성기를 다시 돌리지 않는다. 파일이 계약이므로 파일을 읽어야 한다.
 */
class ContractTest {

    private static final Path CONTRACT = Path.of("..", "fixtures", "contract");

    private static JsonNode expected() throws IOException {
        return new ObjectMapper().readTree(CONTRACT.resolve("expected.json").toFile());
    }

    private static Recon.Ledgers ledgers() {
        return new Recon.Ledgers(
                Csv.accounts(CONTRACT.resolve("source_accounts.csv")).rows(),
                Csv.txns(CONTRACT.resolve("source_txns.csv")).rows(),
                Csv.accounts(CONTRACT.resolve("target_accounts.csv")).rows(),
                Csv.txns(CONTRACT.resolve("target_txns.csv")).rows());
    }

    @Test
    @DisplayName("계약이 적어둔 지적을 하나도 빠짐없이, 더도 말고 낸다")
    void reproducesEveryFindingInTheContract() throws IOException {
        JsonNode want = expected();
        Config config = Config.load();

        // 기준시각과 허용오차를 상수로 쓰지 않는다. 두 판이 같은 값을 따로 들고
        // 있으면 어긋날 수 있어서, 계약이 들고 있는 것을 읽어 넘긴다.
        LocalDate asOf = LocalDate.parse(want.get("params").get("as_of").asText());
        Tolerance tol = config.tolerance(want.get("params").get("tolerance").asText());

        Set<String> got = Recon.run(ledgers(), tol, config, asOf).stream()
                .map(Finding::identity)
                .collect(Collectors.toCollection(TreeSet::new));

        List<String> expectedList = new ArrayList<>();
        want.get("findings").forEach(n -> expectedList.add(n.asText()));
        Set<String> expectedIds = new TreeSet<>(expectedList);

        // 계약의 findings는 리스트라 같은 신원이 두 번 들어올 수 있다. 지금은 없고,
        // 없어야 아래 집합 비교가 리스트 비교만큼 강하다. 중복이 생기면 이 시험이
        // 조용히 느슨해지므로 그때는 여기서 걸린다.
        assertEquals(
                expectedList.size(),
                expectedIds.size(),
                "계약에 같은 신원이 두 번 들어왔다. 집합 비교로는 부족하니 시험을 고쳐야 한다");

        Set<String> missing = new TreeSet<>(expectedIds);
        missing.removeAll(got);
        Set<String> extra = new TreeSet<>(got);
        extra.removeAll(expectedIds);

        assertTrue(
                missing.isEmpty() && extra.isEmpty(),
                () -> "기대했는데 안 나옴 %d건: %s%n기대에 없는데 나옴 %d건: %s"
                        .formatted(missing.size(), first(missing), extra.size(), first(extra)));

        assertEquals(expectedIds.size(), got.size());
    }

    @Test
    @DisplayName("합계 셋이 계약과 같다")
    void totalsMatchTheContract() throws IOException {
        JsonNode want = expected();
        Recon.Ledgers l = ledgers();

        JsonNode source = want.get("totals").get("source");
        JsonNode target = want.get("totals").get("target");

        assertEquals(source.get("잔액").asText(), sum(l.sourceAccounts(), Account::balance));
        assertEquals(target.get("잔액").asText(), sum(l.targetAccounts(), Account::balance));
        assertEquals(
                source.get("미수이자").asText(), sum(l.sourceAccounts(), Account::accruedInterest));
        assertEquals(
                target.get("미수이자").asText(), sum(l.targetAccounts(), Account::accruedInterest));
        assertEquals(source.get("거래액").asText(), sum(l.sourceTxns(), Txn::amount));
        assertEquals(target.get("거래액").asText(), sum(l.targetTxns(), Txn::amount));
    }

    @Test
    @DisplayName("겹을 죽이면 그 겹의 지적만 사라진다")
    void skippingALayerRemovesOnlyThatLayer() throws IOException {
        JsonNode want = expected();
        Config config = Config.load();
        LocalDate asOf = LocalDate.parse(want.get("params").get("as_of").asText());
        Tolerance tol = config.tolerance(want.get("params").get("tolerance").asText());
        Recon.Ledgers l = ledgers();

        List<Finding> all = Recon.run(l, tol, config, asOf);
        List<Finding> withoutL4 = Recon.run(l, tol, config, asOf, Set.of("L4"));

        long l4 = all.stream().filter(f -> f.layer().equals("L4")).count();
        assertTrue(l4 > 0, "계약에 L4 지적이 있어야 이 시험이 뜻을 가진다");
        assertEquals(all.size() - l4, withoutL4.size());
        assertTrue(withoutL4.stream().noneMatch(f -> f.layer().equals("L4")));
    }

    private static <T> String sum(
            List<T> rows, java.util.function.Function<T, java.math.BigDecimal> get) {
        java.math.BigDecimal acc = java.math.BigDecimal.ZERO;
        for (T row : rows) {
            acc = acc.add(get.apply(row));
        }
        return acc.toPlainString();
    }

    /** 어긋난 게 많을 때 앞의 몇 개만 보여준다. 전부 찍으면 읽을 수가 없다. */
    private static String first(Set<String> keys) {
        return keys.stream().limit(8).collect(Collectors.joining(", "));
    }
}
