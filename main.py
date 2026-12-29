"""Ponto de entrada para o PyInstaller: python main.py [--selfcheck ficheiro.json]"""
import os
import sys

if __name__ == "__main__":
    # No executável sem consola, o Tk pode emitir avisos ao carregar fontes.
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if len(sys.argv) >= 3 and sys.argv[1] == "--selfcheck":
        from apkit.selfcheck import run

        raise SystemExit(run(sys.argv[2]))
    from apkit.ui import main

    main()
