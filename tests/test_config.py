"""설정 파일이 읽히는 모양인지.

`config/README.md`가 형식을 못 박아뒀다 — UTF-8, 줄바꿈 LF, 헤더 한 줄,
값에 쉼표 없음. **인용부호 없는 단순 CSV로 읽으므로 그 전제가 깨지면 조용히
틀린다.** 값 하나에 쉼표가 들어가면 칸이 밀리고, 밀린 채로 그럴듯한 숫자가
읽힌다. 판이 둘이라 어느 쪽이 어떻게 밀릴지도 갈린다.

터지는 실패는 알아서 드러나니 여기서 붙드는 건 **조용히 틀리는 쪽**이다.
"""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CONFIG = Path(__file__).resolve().parent.parent / "config"
FILES = ("products.csv", "tax.csv", "rounding.csv", "tolerance.csv")


def _rows(name: str) -> list:
    with open(CONFIG / name, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class TestConfigFiles(unittest.TestCase):
    def test_값에_쉼표가_없다(self):
        """칸 수가 줄마다 같으면 값에 쉼표가 안 들어간 것이다."""
        for name in FILES:
            raw = (CONFIG / name).read_text(encoding="utf-8")
            with self.subTest(name=name):
                widths = {len(l.split(",")) for l in raw.splitlines() if l.strip()}
                self.assertEqual(len(widths), 1, f"{name} 줄마다 칸 수가 다르다")

    def test_줄바꿈이_LF다(self):
        for name in FILES:
            with self.subTest(name=name):
                self.assertEqual((CONFIG / name).read_bytes().count(b"\r"), 0)

    def test_반올림_이름이_아는_것뿐이다(self):
        """자바 RoundingMode.FLOOR 는 음수에서 다르게 돈다 — config/README.md."""
        modes = {r["mode"] for r in _rows("rounding.csv")}
        self.assertTrue(modes <= {"FLOOR", "HALF_UP"}, modes)


if __name__ == "__main__":
    unittest.main()
