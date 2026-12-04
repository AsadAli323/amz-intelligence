"""Safe first look at a downloaded tick zip. Reads only; changes nothing.
Usage (from the project folder):
    .venv\\Scripts\\python backend\\data_ingestion\\inspect_sample.py data\\raw\\YOUR_FILE.zip
"""
import io
import sys
import zipfile


def main(path):
    with zipfile.ZipFile(path) as z:
        print("FILES INSIDE THE ZIP:")
        for info in z.infolist():
            print(f"  {info.filename}  compressed={info.compress_size:,} bytes  "
                  f"unzipped={info.file_size:,} bytes")
        members = [i for i in z.infolist() if not i.is_dir()]
        if not members:
            print("No files inside the zip.")
            return
        info = members[0]
        print(f"\nREADING: {info.filename}\n")
        with z.open(info) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            first_lines = []
            count = 0
            last = ""
            for line in text:
                line = line.rstrip("\r\n")
                if count < 6:
                    first_lines.append(line)
                if line:
                    last = line
                    count += 1
        print("FIRST 6 LINES (line 1 is usually the column names):")
        for ln in first_lines:
            print("  " + ln)
        print("\nLAST LINE:")
        print("  " + last)
        print(f"\nTOTAL NON-EMPTY LINES (including header): {count:,}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Please give the path to the zip file.")
        sys.exit(1)
    main(sys.argv[1])
