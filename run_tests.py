"""
Automated Test Runner
Executes full Pytest suite and outputs pass/fail status for CSZ Hackathon submission.
"""

import sys
import pytest
from pathlib import Path

if __name__ == "__main__":
    print("=" * 65)
    print(" RUNNING AUTOMATED TEST SUITE: HOT RECHARGE MOBILE")
    print(" CSZ Hackathon Verification - Zero Security / Logic Failure Check")
    print("=" * 65)

    test_dir = str(Path(__file__).parent / "tests")
    exit_code = pytest.main(["-v", test_dir])
    
    if exit_code == 0:
        print("\n" + "=" * 65)
        print(" [SUCCESS] 100% OF TESTS PASSED - READY FOR ANONYMOUS JUDGING!")
        print("=" * 65)
    else:
        print("\n" + "=" * 65)
        print(f" [FAILED] Tests failed with exit code: {exit_code}")
        print("=" * 65)
    sys.exit(exit_code)
