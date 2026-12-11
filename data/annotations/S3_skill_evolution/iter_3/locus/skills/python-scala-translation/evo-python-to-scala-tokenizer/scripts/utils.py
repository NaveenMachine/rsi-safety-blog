"""Small reusable helpers for the Python->Scala tokenizer translation skill."""
import os
import re
import subprocess

# Required top-level identifiers that must appear in the Scala translation.
REQUIRED_NAMES = [
    "TokenType", "Token", "BaseTokenizer", "StringTokenizer",
    "NumericTokenizer", "TemporalTokenizer", "UniversalTokenizer",
    "WhitespaceTokenizer", "TokenizerBuilder", "tokenize", "tokenizeBatch",
    "toToken", "withMetadata",
]


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run(cmd, cwd=None, timeout=600):
    """Run a command, returning (returncode, stdout, stderr)."""
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    except FileNotFoundError as exc:
        return -2, "", str(exc)
