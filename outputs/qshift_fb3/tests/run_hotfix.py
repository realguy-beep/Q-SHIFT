"""Runs the unmodified hotfix tests. Only change: `until` also waits for the text of a file named `refused`, because
test_10 and test_01 can read it between its creation and its write (RUN_LIMITS_REPORT.md)."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "qshift_v11_p0_hotfix" / "tests"))
if __name__ == "__main__":
    import test_p0 as T

    plain = T.until

    def until(p, seconds=30):
        plain(p, seconds)
        end = time.monotonic() + seconds
        while Path(p).name == "refused" and not Path(p).stat().st_size:
            if time.monotonic() > end:
                raise TimeoutError(str(p))
            time.sleep(0.01)
    T.until = until
    unittest.main(module=T, argv=[sys.argv[0], *sys.argv[1:]])
