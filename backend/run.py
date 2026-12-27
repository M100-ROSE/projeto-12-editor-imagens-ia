"""Entrypoint do backend do editor de imagens.

Uso local:   python run.py            (porta padrao 5000; defina PORT para mudar)
Producao:    gunicorn --bind 0.0.0.0:${PORT:-5000} run:app
"""

from __future__ import annotations

import os

from editor import criar_app

app = criar_app()

if __name__ == "__main__":
    porta = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "0.0.0.0")
    app.run(host=host, port=porta, debug=False, threaded=True)
