"""Restore the fixed v2.1.0 release data to recorded run folders."""
import argparse
import hashlib
from pathlib import Path
import shutil
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
SHA256="99730a8d264c74ae616b872936d9f651c082bcd372a3f95bbcf3739f1dd5f573"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    with args.archive.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=SHA256:
            raise SystemExit("Archive checksum mismatch")
    with ZipFile(args.archive) as z:
        for member in z.infolist():
            dest=(ROOT/member.filename).resolve()
            if not dest.is_relative_to(ROOT/"runs") or dest.suffix!=".dat":
                raise SystemExit("Unexpected archive member")
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(member) as reader,dest.open("wb") as writer:
                shutil.copyfileobj(reader,writer)
    print("Reference traces restored.")

if __name__=="__main__":main()
