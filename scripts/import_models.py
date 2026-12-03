"""Import locally licensed NI model cards. Compare the electrical data, excluding export headers."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    args = parser.parse_args()
    source = args.export.read_text(encoding="utf-8-sig")
    cards = source[source.index(".MODEL "):].replace(".ENDS 2N7000/ON\n", ".ENDS 2N7000/ON__MOS__1\n")
    library = ROOT / "circuits/v2"
    expected = json.loads((library / "model-fingerprint.json").read_text())["normalized_cards_sha256"]
    if hashlib.sha256(cards.encode()).hexdigest() != expected:
        raise SystemExit("Model cards differ from the reference export. Use the release's matching course model pack.")
    (library / "device-models.inc").write_text(cards, encoding="utf-8")
    (ROOT / "circuits/ecen326/models.inc").write_text(cards, encoding="utf-8")
    print("Reference model fingerprint verified. Local V1 and V2 includes installed.")

if __name__ == "__main__":
    main()
