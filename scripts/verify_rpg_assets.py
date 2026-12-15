"""Check the active map, eight character sheets and the pinned font."""
from demo_launcher import ROOT, resource_errors

errors = resource_errors(ROOT)
if errors:
    raise SystemExit("\n".join(errors))

fonts = ROOT / "public/assets/fonts/fusion-pixel"
assert "SIL OPEN FONT LICENSE Version 1.1" in (fonts / "OFL.txt").read_text(encoding="utf-8-sig")
for license in ["ark-pixel/OFL.txt", "cubic-11/OFL.txt", "galmuri/LICENSE.txt"]:
    assert (fonts / "LICENSES" / license).is_file()
print("PASS: pinned campus image, collision and road maps, eight 96x128 character sheets, and pinned font and licenses.")
