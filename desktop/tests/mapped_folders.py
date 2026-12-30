"""Drive mappings can be checked without requiring a live Windows share."""
from pathlib import Path, PureWindowsPath as Win
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from selection import mapped_target

folder = Win("P:/Family/Trip")
share = Win("//server/photos")
assert mapped_target(folder, share, share / "Family/Trip")
assert mapped_target(folder, share / "Albums", share / "Albums/Family/Trip")
assert not mapped_target(folder, share, share / "Other/Trip")
assert not mapped_target(folder, share, Win("//other/photos/Family/Trip"))
assert not mapped_target(folder, Win("C:/"), Win("C:/Family/Trip"))
assert not mapped_target(Win("P:Trip"), share, share / "Trip")
assert not mapped_target(share / "Trip", share, share / "Trip")
assert not mapped_target(folder, Win("//?/C:/"), Win("//?/C:/Family/Trip"))
print("Mapped folders and redirection checks passed")
