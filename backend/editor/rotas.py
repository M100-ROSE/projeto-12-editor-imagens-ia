"""Rotas HTTP da API do editor de imagens (todas sob /api)."""

from __future__ import annotations

import base64
import binascii
import io
import re
import uuid
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request, send_file
from PIL import Image

from . import __version__, processamento
from .erros import ErroApi

api = Blueprint("api", __name__, url_prefix="/api")

RE_ID = re.compile(r"^[0-9a-f]{32}$")
RE_ESPACOS = re.compile(r"\s+")
CARACTERES_PROIBIDOS_NOME = set('<>:"|?*')


# ---------------------------------------------------------------------- apoio
def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _novo_id() -> str:
    return uuid.uuid4().hex


def _armazenamento():
    return current_app.extensions["editor_armazenamento"]


def _config() -> dict:
    return current_app.config["EDITOR"]


def _corpo_json() -> dict:
    if not request.is_json:
        raise ErroApi(
            400,
            "REQUISICAO_INVALIDA",
            "Envie um corpo JSON com Content-Type application/json.",
        )
    corpo = request.get_json(silent=True)
    if corpo is None:
        raise ErroApi(400, "JSON_INVALIDO", "O corpo da requisicao nao contem um JSON valido.")
    if not isinstance(corpo, dict):
        raise ErroApi(400, "REQUISICAO_INVALIDA", "O corpo da requisicao deve ser um objeto JSON.")
    return corpo


def _validar_id_imagem(imagem_id: str) -> dict:
    arm = _armazenamento()
    if not RE_ID.match(imagem_id or ""):
        raise ErroApi(404, "IMAGEM_NAO_ENCONTRADA", "Imagem nao encontrada.")
    imagem = arm.obter_imagem(imagem_id)
    if imagem is None:
        raise ErroApi(404, "IMAGEM_NAO_ENCONTRADA", "Imagem nao encontrada.")
    return imagem


def _validar_id_versao(versao_id: str) -> dict:
    arm = _armazenamento()
    if not RE_ID.match(versao_id or ""):
        raise ErroApi(404, "VERSAO_NAO_ENCONTRADA", "Versao nao encontrada.")
    versao = arm.obter_versao(versao_id)
    if versao is None:
        raise ErroApi(404, "VERSAO_NAO_ENCONTRADA", "Versao nao encontrada.")
    return versao


def _serializar_versao(versao: dict) -> dict:
    return {
        "id": versao["id"],
        "imagemId": versao["imagemId"],
        "versaoBaseId": versao.get("versaoBaseId"),
        "numero": versao["numero"],
        "operacao": versao["operacao"],
        "parametros": versao.get("parametros", {}),
        "simulado": bool(versao.get("simulado")),
        "motor": versao.get("motor"),
        "descricao": versao.get("descricao", ""),
        "largura": versao["largura"],
        "altura": versao["altura"],
        "formato": versao["formato"],
        "mimeType": versao["mimeType"],
        "tamanhoBytes": versao["tamanhoBytes"],
        "criadoEm": versao["criadoEm"],
        "processadoEm": versao["processadoEm"],
        "url": versao["url"],
    }


def _serializar_imagem(imagem: dict, versoes: list[dict] | None = None) -> dict:
    dados = {
        "id": imagem["id"],
        "nome": imagem["nome"],
        "formato": imagem["formato"],
        "mimeType": imagem["mimeType"],
        "largura": imagem["largura"],
        "altura": imagem["altura"],
        "tamanhoBytes": imagem["tamanhoBytes"],
        "criadoEm": imagem["criadoEm"],
        "url": imagem["url"],
        "versaoAtualId": imagem.get("versaoAtualId"),
        "totalVersoes": int(imagem.get("totalVersoes", 0)),
    }
    if versoes is not None:
        dados["versoes"] = [_serializar_versao(v) for v in versoes]
    return dados


def _sanitizar_nome(nome, extensao: str, imagem_id: str) -> str:
    limpo = ""
    if isinstance(nome, str):
        limpo = nome.replace("\\", "/").split("/")[-1]
        limpo = "".join(ch for ch in limpo if ch.isprintable() and ch not in CARACTERES_PROIBIDOS_NOME)
        limpo = limpo.strip().strip(".")[:120].strip()
    if not limpo:
        return f"imagem-{imagem_id[:8]}.{extensao}"
    if "." not in limpo:
        limpo = f"{limpo}.{extensao}"
    return limpo


def _decodificar_base64(texto) -> bytes:
    if not isinstance(texto, str) or not texto.strip():
        raise ErroApi(
            422,
            "VALIDACAO",
            "Dados invalidos para criar imagem.",
            {"campos": {"imagemBase64": '"imagemBase64" e obrigatorio e deve ser texto em base64.'}},
        )
    valor = texto.strip()
    if valor.startswith("data:"):
        cabecalho, separador, resto = valor.partition(",")
        if not separador or ";base64" not in cabecalho.lower():
            raise ErroApi(400, "BASE64_INVALIDO", 'O data URL em "imagemBase64" nao esta em base64.')
        valor = resto
    valor = RE_ESPACOS.sub("", valor)
    valor += "=" * (-len(valor) % 4)
    try:
        dados = base64.b64decode(valor, validate=True)
    except (binascii.Error, ValueError):
        raise ErroApi(400, "BASE64_INVALIDO", 'O campo "imagemBase64" nao contem base64 valido.')
    if not dados:
        raise ErroApi(400, "ARQUIVO_VAZIO", "A imagem enviada esta vazia.")
    return dados


def _erro_muito_grande() -> ErroApi:
    limite = _config()["max_bytes"]
    return ErroApi(
        413,
        "ARQUIVO_MUITO_GRANDE",
        f"A imagem excede o tamanho maximo permitido de {limite / (1024 * 1024):g} MB.",
        {"maxBytes": limite},
    )


def _enviar_arquivo(registro: dict):
    arm = _armazenamento()
    try:
        caminho = arm.caminho_arquivo(registro)
    except ValueError:
        raise ErroApi(404, "ARQUIVO_NAO_ENCONTRADO", "Arquivo nao encontrado.")
    if not caminho.is_file():
        raise ErroApi(404, "ARQUIVO_NAO_ENCONTRADO", "Arquivo nao encontrado no armazenamento.")
    return send_file(
        caminho,
        mimetype=registro["mimeType"],
        download_name=registro.get("nome") or caminho.name,
        max_age=0,
    )


# --------------------------------------------------------------------- health
@api.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "servico": "editor-imagens-ia-api",
            "versao": __version__,
            "timestamp": _agora(),
            "capacidades": {
                "pillow": True,
                "pillowVersao": processamento.PILLOW_VERSAO,
                "opencv": processamento.OPENCV_DISPONIVEL,
                "opencvVersao": processamento.OPENCV_VERSAO,
                "operacoes": processamento.operacoes_disponiveis(),
                "operacoesSimuladas": sorted(processamento.OPERACOES_SIMULADAS),
                "filtroIa": {
                    "motor": "opencv" if processamento.OPENCV_DISPONIVEL else "pillow",
                    "simulado": not processamento.OPENCV_DISPONIVEL,
                    "estilos": list(processamento.ESTILOS_IA.keys()),
                },
                "removerFundo": {"motor": "pillow", "simulado": True, "tecnica": "flood-fill pelos cantos"},
                "limites": {
                    "maxBytes": _config()["max_bytes"],
                    "maxLado": processamento.MAX_LADO,
                    "maxPixels": processamento.MAX_PIXELS,
                    "maxPixelsFiltroPesado": processamento.MAX_PIXELS_FILTRO_PESADO,
                    "formatosAceitos": list(processamento.FORMATOS_ACEITOS.keys()),
                },
            },
        }
    )


# -------------------------------------------------------------------- imagens
@api.post("/imagens")
def criar_imagem():
    arm = _armazenamento()
    limite_bytes = _config()["max_bytes"]

    if request.mimetype == "multipart/form-data":
        arquivo = request.files.get("imagem")
        if arquivo is None:
            raise ErroApi(
                400,
                "REQUISICAO_INVALIDA",
                'Envie a imagem no campo multipart "imagem".',
                {"campos": {"imagem": "Campo obrigatorio."}},
            )
        dados = arquivo.read()
        nome_bruto = arquivo.filename or ""
    elif request.is_json:
        corpo = _corpo_json()
        nome_bruto = corpo.get("nome")
        if nome_bruto is not None and not isinstance(nome_bruto, str):
            raise ErroApi(
                422,
                "VALIDACAO",
                "Dados invalidos para criar imagem.",
                {"campos": {"nome": '"nome" deve ser texto.'}},
            )
        dados = _decodificar_base64(corpo.get("imagemBase64"))
    else:
        raise ErroApi(
            400,
            "REQUISICAO_INVALIDA",
            'Use multipart/form-data (campo "imagem") ou application/json ({ "imagemBase64": "..." }).',
        )

    if len(dados) > limite_bytes:
        raise _erro_muito_grande()

    info = processamento.inspecionar_imagem(dados)

    imagem_id = _novo_id()
    nome = _sanitizar_nome(nome_bruto, info["extensao"], imagem_id)
    caminho_relativo = f"arquivos/{imagem_id}_original.{info['extensao']}"

    registro = {
        "id": imagem_id,
        "nome": nome,
        "formato": info["formato"],
        "mimeType": info["mimeType"],
        "largura": info["largura"],
        "altura": info["altura"],
        "tamanhoBytes": len(dados),
        "criadoEm": _agora(),
        "arquivo": caminho_relativo,
        "url": f"/api/imagens/{imagem_id}/arquivo",
        "versaoAtualId": None,
        "totalVersoes": 0,
    }

    caminho = arm.salvar_arquivo(caminho_relativo, dados)
    try:
        arm.inserir_imagem(registro)
    except Exception:
        caminho.unlink(missing_ok=True)
        raise

    return jsonify(_serializar_imagem(registro, versoes=[])), 201


@api.get("/imagens")
def listar_imagens():
    arm = _armazenamento()
    imagens = arm.listar_imagens()
    # mais recentes primeiro; em empate de timestamp, a ultima inserida vem antes
    imagens = list(reversed(imagens))
    imagens.sort(key=lambda i: i.get("criadoEm") or "", reverse=True)
    return jsonify(
        {
            "total": len(imagens),
            "imagens": [_serializar_imagem(imagem) for imagem in imagens],
        }
    )


@api.get("/imagens/<imagem_id>")
def obter_imagem(imagem_id: str):
    imagem = _validar_id_imagem(imagem_id)
    versoes = _armazenamento().versoes_da_imagem(imagem_id)
    return jsonify(_serializar_imagem(imagem, versoes=versoes))


@api.get("/imagens/<imagem_id>/arquivo")
def obter_arquivo_original(imagem_id: str):
    imagem = _validar_id_imagem(imagem_id)
    return _enviar_arquivo(imagem)


@api.get("/imagens/<imagem_id>/versoes")
def listar_versoes(imagem_id: str):
    imagem = _validar_id_imagem(imagem_id)
    versoes = _armazenamento().versoes_da_imagem(imagem_id)
    return jsonify(
        {
            "imagemId": imagem["id"],
            "versaoAtualId": imagem.get("versaoAtualId"),
            "total": len(versoes),
            "versoes": [_serializar_versao(v) for v in versoes],
        }
    )


# -------------------------------------------------------------------- edicoes
@api.post("/imagens/<imagem_id>/editar")
def editar_imagem(imagem_id: str):
    arm = _armazenamento()
    imagem = _validar_id_imagem(imagem_id)
    corpo = _corpo_json()

    campos: dict = {}
    operacao = corpo.get("operacao")
    if not isinstance(operacao, str) or operacao not in processamento.OPERACOES:
        campos["operacao"] = (
            f'"operacao" deve ser uma de: {", ".join(processamento.operacoes_disponiveis())}.'
        )
    parametros = corpo.get("parametros", {})
    if parametros is None:
        parametros = {}
    if not isinstance(parametros, dict):
        campos["parametros"] = '"parametros" deve ser um objeto JSON.'
    versao_base_id = corpo.get("versaoBaseId")
    if versao_base_id is not None and not isinstance(versao_base_id, str):
        campos["versaoBaseId"] = '"versaoBaseId" deve ser texto.'
    if campos:
        raise ErroApi(422, "VALIDACAO", "Dados invalidos para edicao.", {"campos": campos})

    # imagem base: versao escolhida > ultima versao > original
    base = None
    if versao_base_id is not None:
        base = arm.obter_versao(versao_base_id)
        if base is None or base["imagemId"] != imagem_id:
            raise ErroApi(
                404,
                "VERSAO_NAO_ENCONTRADA",
                f'Versao base "{versao_base_id}" nao encontrada para esta imagem.',
            )
    elif imagem.get("versaoAtualId"):
        base = arm.obter_versao(imagem["versaoAtualId"])
        if base is None:
            raise ErroApi(500, "ERRO_INTERNO", "Versao atual da imagem esta inconsistente.")

    registro_base = base if base is not None else imagem
    caminho_base = arm.caminho_arquivo(registro_base)
    if not caminho_base.is_file():
        raise ErroApi(500, "ARQUIVO_BASE_AUSENTE", "O arquivo da imagem base nao foi encontrado no armazenamento.")

    try:
        with Image.open(caminho_base) as aberta:
            aberta.load()
            img_base = aberta.copy()
    except Exception:
        raise ErroApi(500, "ARQUIVO_BASE_INVALIDO", "Nao foi possivel abrir a imagem base para edicao.")

    resultado = processamento.processar(img_base, operacao, parametros)

    buffer = io.BytesIO()
    resultado.imagem.save(buffer, format="PNG")
    conteudo = buffer.getvalue()

    versao_id = _novo_id()
    caminho_relativo = f"arquivos/{versao_id}.png"
    numero = max((v["numero"] for v in arm.versoes_da_imagem(imagem_id)), default=0) + 1
    agora = _agora()
    largura, altura = resultado.imagem.size

    versao = {
        "id": versao_id,
        "imagemId": imagem_id,
        "versaoBaseId": base["id"] if base is not None else None,
        "numero": numero,
        "operacao": operacao,
        "parametros": resultado.parametros,
        "simulado": bool(resultado.simulado),
        "motor": resultado.motor,
        "descricao": resultado.descricao,
        "largura": largura,
        "altura": altura,
        "formato": "PNG",
        "mimeType": "image/png",
        "tamanhoBytes": len(conteudo),
        "criadoEm": agora,
        "processadoEm": agora,
        "arquivo": caminho_relativo,
        "url": f"/api/versoes/{versao_id}/arquivo",
    }

    caminho_versao = arm.salvar_arquivo(caminho_relativo, conteudo)
    try:
        arm.registrar_versao(versao)
    except Exception:
        caminho_versao.unlink(missing_ok=True)
        raise

    resposta = {
        "id": imagem_id,
        "versaoId": versao_id,
        "versaoBaseId": versao["versaoBaseId"],
        "numero": numero,
        "url": versao["url"],
        "operacao": operacao,
        "processadoEm": agora,
        "simulado": versao["simulado"],
        "motor": versao["motor"],
        "parametros": versao["parametros"],
        "descricao": versao["descricao"],
        "largura": largura,
        "altura": altura,
        "formato": versao["formato"],
        "mimeType": versao["mimeType"],
        "tamanhoBytes": versao["tamanhoBytes"],
    }
    return jsonify(resposta), 201


@api.get("/versoes/<versao_id>/arquivo")
def obter_arquivo_versao(versao_id: str):
    versao = _validar_id_versao(versao_id)
    return _enviar_arquivo(
        {**versao, "nome": f"{versao['id']}-v{versao['numero']}-{versao['operacao']}.png"}
    )
