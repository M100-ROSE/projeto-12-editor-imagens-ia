"""Editor de imagens com IA (simulada) — backend Flask.

Factory ``criar_app`` monta a aplicacao, o armazenamento em JSON local e as rotas.
"""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask
from flask_cors import CORS

__version__ = "1.0.0"

from . import armazenamento, erros, rotas  # noqa: E402  (rotas importa __version__)

BASE_DIR = Path(__file__).resolve().parent.parent
DIR_DADOS_PADRAO = BASE_DIR / "dados"

# Limites padrao (podem ser sobrescritos ao chamar criar_app)
MAX_BYTES_PADRAO = 15 * 1024 * 1024  # 15 MB por imagem


def _origens_cors() -> str | list[str]:
    bruto = os.environ.get("CORS_ORIGINS", "*").strip()
    if bruto == "*" or not bruto:
        return "*"
    return [origem.strip() for origem in bruto.split(",") if origem.strip()]


def criar_app(dir_dados: str | os.PathLike | None = None, max_bytes: int | None = None) -> Flask:
    """Cria a aplicacao Flask.

    dir_dados: diretorio de persistencia (padrao: env EDITOR_DIR_DADOS ou <backend>/dados).
    max_bytes: tamanho maximo aceito para cada imagem (padrao: env EDITOR_MAX_BYTES ou 15 MB).
    """
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    diretorio = Path(dir_dados or os.environ.get("EDITOR_DIR_DADOS") or DIR_DADOS_PADRAO).resolve()
    limite_bytes = int(max_bytes or os.environ.get("EDITOR_MAX_BYTES") or MAX_BYTES_PADRAO)

    app.config["EDITOR"] = {
        "dir_dados": diretorio,
        "max_bytes": limite_bytes,
        # base64 cresce ~33% em relacao ao arquivo; folga para o envelope JSON/multipart
        "max_conteudo_requisicao": int(limite_bytes * 1.4) + 64 * 1024,
    }
    app.config["MAX_CONTENT_LENGTH"] = app.config["EDITOR"]["max_conteudo_requisicao"]

    CORS(app, resources={r"/api/*": {"origins": _origens_cors()}})

    armazenamento_inst = armazenamento.Armazenamento(diretorio)
    armazenamento_inst.carregar()
    app.extensions["editor_armazenamento"] = armazenamento_inst

    erros.registrar_handlers(app)
    app.register_blueprint(rotas.api)

    return app
