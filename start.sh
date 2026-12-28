#!/usr/bin/env bash
# Start de app. Maakt zo nodig eerst .venv aan en installeert de pakketten.
# Opties gaan door naar app.py, bijvoorbeeld: ./start.sh --snelkoppeling
set -e
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
python=.venv/bin/python
klaar=.venv/requirements.txt    # kopie van de lijst die het laatst is geïnstalleerd

if ! "$python" -m pip --version >/dev/null 2>&1; then
    for p in python3 python3.13 python3.14 python3.12 python3.11 python3.10 ""; do
        "$p" -c 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 14))' 2>/dev/null && break
    done
    if [ -z "$p" ]; then
        echo "Python 3.10 to 3.14 was not found. Install it and try again."
        exit 1
    fi
    echo "Creating the Python environment (.venv)..."
    schoon=
    "$python" -c "" 2>/dev/null || schoon=--clear    # een kapotte omgeving helemaal opnieuw maken
    if ! "$p" -m venv $schoon .venv; then
        echo "This failed. On Ubuntu or Debian, first run: sudo apt install python3-venv"
        exit 1
    fi
fi

if ! cmp -s workspace/requirements.txt "$klaar"; then
    echo "Installing the packages. The first time this can take a few minutes..."
    if ! "$python" -m pip install -r workspace/requirements.txt; then
        echo "Installing failed. Check the internet connection and try again."
        exit 1
    fi
    cp workspace/requirements.txt "$klaar"
fi

exec "$python" workspace/app.py "$@"
