"""Erros da API e handlers que garantem respostas JSON em pt-BR."""

from __future__ import annotations

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException


class ErroApi(Exception):
    """Erro de aplicacao com status HTTP, codigo legivel por maquina e mensagem."""

    def __init__(self, status: int, codigo: str, mensagem: str, detalhes=None):
        super().__init__(mensagem)
        self.status = status
        self.codigo = codigo
        self.mensagem = mensagem
        self.detalhes = detalhes


def corpo_erro(codigo: str, mensagem: str, detalhes=None, **extras) -> dict:
    corpo = {"codigo": codigo, "mensagem": mensagem}
    if detalhes is not None:
        corpo["detalhes"] = detalhes
    corpo.update(extras)
    return {"erro": corpo}


def registrar_handlers(app: Flask) -> None:
    @app.errorhandler(ErroApi)
    def _erro_api(erro: ErroApi):
        return jsonify(corpo_erro(erro.codigo, erro.mensagem, erro.detalhes)), erro.status

    @app.errorhandler(404)
    def _nao_encontrado(erro):
        return (
            jsonify(
                corpo_erro(
                    "ROTA_NAO_ENCONTRADA",
                    f"Rota {request.method} {request.path} nao encontrada.",
                )
            ),
            404,
        )

    @app.errorhandler(405)
    def _metodo_nao_permitido(erro):
        return (
            jsonify(
                corpo_erro(
                    "METODO_NAO_PERMITIDO",
                    f"O metodo {request.method} nao e permitido para {request.path}.",
                )
            ),
            405,
        )

    @app.errorhandler(413)
    def _muito_grande(erro):
        limite = app.config["EDITOR"]["max_bytes"]
        return (
            jsonify(
                corpo_erro(
                    "ARQUIVO_MUITO_GRANDE",
                    f"A requisicao excede o limite permitido. Tamanho maximo da imagem: {limite // (1024 * 1024)} MB.",
                    {"maxBytes": limite},
                )
            ),
            413,
        )

    @app.errorhandler(HTTPException)
    def _http_exception(erro: HTTPException):
        codigos = {400: "REQUISICAO_INVALIDA", 415: "MIDIA_NAO_SUPORTADA"}
        status = erro.code or 500
        return (
            jsonify(
                corpo_erro(
                    codigos.get(status, "ERRO_HTTP"),
                    erro.description or "Erro na requisicao.",
                )
            ),
            status,
        )

    @app.errorhandler(Exception)
    def _erro_interno(erro: Exception):
        app.logger.exception("Erro interno nao tratado")
        return (
            jsonify(corpo_erro("ERRO_INTERNO", "Erro interno do servidor.")),
            500,
        )
