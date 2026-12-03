#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Imprime "hello world!" para comprobar que scripts-tools está instalado y en el PATH.

Uso:
  hello_world_copilot
"""

def main():
  print("hello world!")


if __name__ == '__main__':
  main()