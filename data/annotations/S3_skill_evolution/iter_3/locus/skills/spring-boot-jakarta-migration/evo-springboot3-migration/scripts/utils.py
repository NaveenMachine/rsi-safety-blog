"""Shared helpers for the Spring Boot 2.7 -> 3.2 migration skill."""
import os
import re


def read_text(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def find_java_files(root):
    """Return all .java files under root/src (main + test)."""
    results = []
    src = os.path.join(root, 'src')
    if not os.path.isdir(src):
        return results
    for dirpath, _dirs, files in os.walk(src):
        for name in files:
            if name.endswith('.java'):
                results.append(os.path.join(dirpath, name))
    return results


def pom_path(root):
    return os.path.join(root, 'pom.xml')
