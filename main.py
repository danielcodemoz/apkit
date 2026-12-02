"""Ponto de entrada para o PyInstaller: python main.py [--selfcheck ficheiro.json]"""
import sys

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selfcheck":
        from apkit.selfcheck import run

        raise SystemExit(run(sys.argv[2]))
    from apkit.ui import main

    main()
