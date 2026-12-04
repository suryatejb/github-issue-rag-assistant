"""Check every report number and verify that the complete report regenerates."""

import difflib
import sys

from build_report import REPORT, build, extract_numbers


def main() -> int:
    expected, count = build()
    actual = (REPORT / "REPORT.md").read_text(encoding="utf-8")
    if actual != expected:
        print("FAIL: report differs from the source-derived report.")
        print("".join(difflib.unified_diff(expected.splitlines(True), actual.splitlines(True),
                                           fromfile="generated", tofile="report"))[:5000])
        return 1
    actual_count = len(extract_numbers(actual))
    if count != actual_count:
        print(f"FAIL: extracted {actual_count} numeric tokens but mapped {count}.")
        return 1
    print(f"PASS: extracted and source-checked all {count} numeric tokens; complete report matches regeneration.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
