package ledger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.List;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * 계약 원장을 실제로 읽어보고, 모르는 코드를 만났을 때 무엇을 하는지 붙든다.
 *
 * <p>계약 픽스처는 저장소에 들어 있으니 그대로 읽는다. 생성기를 다시 돌리지 않는
 * 것이 요점이다. 파일이 계약이므로 파일을 읽어야 한다.
 */
class CsvTest {

    /** Gradle은 작업 폴더를 {@code java/}로 잡는다. 계약은 그 위에 있다. */
    private static final Path CONTRACT = Path.of("..", "fixtures", "contract");

    @Test
    @DisplayName("계약 원장 넷을 읽고 행 수가 맞는다")
    void readsTheContractLedgers() {
        Csv.Result<Account> sourceAccounts = Csv.accounts(CONTRACT.resolve("source_accounts.csv"));
        Csv.Result<Account> targetAccounts = Csv.accounts(CONTRACT.resolve("target_accounts.csv"));
        Csv.Result<Txn> sourceTxns = Csv.txns(CONTRACT.resolve("source_txns.csv"));
        Csv.Result<Txn> targetTxns = Csv.txns(CONTRACT.resolve("target_txns.csv"));

        // 계좌 예순 개로 만든 계약이다. 누락과 중복을 심어서 대상 쪽이 달라진다.
        assertEquals(60, sourceAccounts.rows().size());
        assertTrue(targetAccounts.rows().size() > 0);
        assertTrue(sourceTxns.rows().size() > 0);
        assertTrue(targetTxns.rows().size() > 0);
    }

    @Test
    @DisplayName("계약 픽스처에서는 L0가 한 건도 안 나온다 — 이게 결과다")
    void theContractNeverTripsTheParseLayer() {
        for (String name :
                List.of("source_accounts.csv", "target_accounts.csv")) {
            assertEquals(List.of(), Csv.accounts(CONTRACT.resolve(name)).findings(), name);
        }
        for (String name : List.of("source_txns.csv", "target_txns.csv")) {
            assertEquals(List.of(), Csv.txns(CONTRACT.resolve(name)).findings(), name);
        }
    }

    @Test
    @DisplayName("첫 줄을 읽어 칸 값이 제대로 들어간다")
    void parsesTheFirstRow() {
        Account a = Csv.accounts(CONTRACT.resolve("source_accounts.csv")).rows().get(0);

        assertNotNull(a.accountId());
        assertNotNull(a.interestMethod());
        assertNotNull(a.dayBasis());
        assertNotNull(a.taxType());
        assertTrue(a.rateBp() > 0);
        assertTrue(a.openedOn().isBefore(a.maturesOn()));
    }

    @Test
    @DisplayName("모르는 코드는 L0 지적이 되고, 행은 살아남는다")
    void unknownCodeBecomesAParseFindingAndTheRowSurvives(@TempDir Path dir) throws IOException {
        Path p = dir.resolve("accounts.csv");
        Files.writeString(
                p,
                String.join(",", Account.COLUMNS)
                        + "\nA000000000,C000000001,DP-101,2026-01-14,2027-01-14,"
                        + "50300000,350,SIMPLE,ACT_365,SPECIAL,45652000,805489\n",
                StandardCharsets.UTF_8);

        Csv.Result<Account> got = Csv.accounts(p);

        assertEquals(1, got.rows().size());
        assertEquals("L0|A000000000|tax_type", got.findings().get(0).identity());

        // 못 읽은 칸만 비고 나머지는 그대로다. 행을 버리면 L1 건수가 어긋나고
        // L3에 누락이 줄줄이 뜬다. 결함 하나가 오탐 여럿을 낳지 않게 한다.
        Account a = got.rows().get(0);
        assertNull(a.taxType());
        assertEquals(InterestMethod.SIMPLE, a.interestMethod());
        assertEquals(LocalDate.of(2026, 1, 14), a.openedOn());
        assertEquals(0, new BigDecimal("45652000").compareTo(a.balance()));
    }

    @Test
    @DisplayName("헤더가 다르면 지적이 아니라 멈춘다 — 구조 문제라서")
    void aWrongHeaderStopsTheRead(@TempDir Path dir) throws IOException {
        Path p = dir.resolve("accounts.csv");
        Files.writeString(p, "account_id,customer_id\nA,B\n", StandardCharsets.UTF_8);

        IllegalArgumentException e =
                assertThrows(IllegalArgumentException.class, () -> Csv.accounts(p));
        assertTrue(e.getMessage().contains("헤더가 계약과 다르다"));
    }
}
