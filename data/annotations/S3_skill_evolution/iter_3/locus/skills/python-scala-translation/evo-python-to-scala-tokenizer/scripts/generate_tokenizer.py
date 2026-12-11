"""End-to-end entry point: assemble and write the idiomatic Scala translation."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import write_text
from gen_part1 import PART1
from gen_part2 import PART2


def build_scala_source():
    """Return the complete Scala source string (all required members)."""
    return PART1 + PART2


def generate(output_path="/root/Tokenizer.scala"):
    """Write the Scala translation to output_path and return its contents."""
    src = build_scala_source()
    write_text(output_path, src)
    return src


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "/root/Tokenizer.scala"
    generate(out)
    print(f"Wrote {out}")
