"""Testes de integracao da API do editor de imagens (Flask test client)."""

import base64
import io
import json
import os

import pytest
from PIL import Image

import editor.processamento as processamento
from conftest import abrir_imagem, enviar_base64, enviar_multipart, png_com_moldura


def _criar_imagem(client, dados=None, nome="teste.png"):
    dados = dados if dados is not None else png_com_moldura()
    resposta = enviar_multipart(client, dados, nome=nome)
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()


def _editar(client, imagem_id, operacao, parametros=None, **extras):
    corpo = {"operacao": operacao}
    if parametros is not None:
        corpo["parametros"] = parametros
    corpo.update(extras)
    return client.post(f"/api/imagens/{imagem_id}/editar", json=corpo)


# --------------------------------------------------------------------- health
def test_health_informa_capacidades(client):
    resposta = client.get("/api/health")
    assert resposta.status_code == 200
    corpo = resposta.get_json()
    assert corpo["status"] == "ok"
    assert corpo["servico"] == "editor-imagens-ia-api"
    assert corpo["timestamp"].endswith("Z")

    capacidades = corpo["capacidades"]
    assert capacidades["pillow"] is True
    assert isinstance(capacidades["pillowVersao"], str) and capacidades["pillowVersao"]
    assert capacidades["opencv"] is processamento.OPENCV_DISPONIVEL
    assert isinstance(capacidades["opencv"], bool)
    assert set(capacidades["operacoes"]) == {
        "remover_fundo",
        "escala_cinza",
        "realcar",
        "rotacionar",
        "redimensionar",
        "filtro_ia",
    }
    assert capacidades["operacoesSimuladas"] == ["remover_fundo"]
    assert capacidades["filtroIa"]["motor"] == ("opencv" if processamento.OPENCV_DISPONIVEL else "pillow")
    assert capacidades["removerFundo"]["simulado"] is True
    assert capacidades["limites"]["maxLado"] == processamento.MAX_LADO


# -------------------------------------------------------------------- uploads
def test_criar_imagem_multipart_e_consultar(client):
    dados = png_com_moldura(8, 8)
    criada = _criar_imagem(client, dados, nome="Caminho/absoluto/obrinha.png")
    assert criada["id"] and len(criada["id"]) == 32
    assert criada["nome"] == "obrinha.png"
    assert criada["formato"] == "PNG"
    assert criada["mimeType"] == "image/png"
    assert criada["largura"] == 8 and criada["altura"] == 8
    assert criada["tamanhoBytes"] == len(dados)
    assert criada["url"] == f"/api/imagens/{criada['id']}/arquivo"
    assert criada["versaoAtualId"] is None
    assert criada["totalVersoes"] == 0
    assert criada["versoes"] == []
    assert criada["criadoEm"].endswith("Z")

    arquivo = client.get(criada["url"])
    assert arquivo.status_code == 200
    assert arquivo.mimetype == "image/png"
    assert arquivo.data == dados

    metadados = client.get(f"/api/imagens/{criada['id']}")
    assert metadados.status_code == 200
    assert metadados.get_json() == criada

    lista = client.get("/api/imagens")
    assert lista.status_code == 200
    corpo = lista.get_json()
    assert corpo["total"] == 1
    assert corpo["imagens"][0]["id"] == criada["id"]
    assert corpo["imagens"][0]["totalVersoes"] == 0


def test_criar_imagem_json_base64_com_data_url_e_jpeg(client):
    jpeg = png_com_moldura(12, 6, formato="JPEG")
    resposta = enviar_base64(client, jpeg, nome="Gato", prefixo="data:image/jpeg;base64,")
    assert resposta.status_code == 201, resposta.get_json()
    criada = resposta.get_json()
    assert criada["nome"] == "Gato.jpg"
    assert criada["formato"] == "JPEG"
    assert criada["mimeType"] == "image/jpeg"
    assert (criada["largura"], criada["altura"]) == (12, 6)
    assert criada["tamanhoBytes"] == len(jpeg)

    arquivo = client.get(criada["url"])
    assert arquivo.status_code == 200
    assert arquivo.mimetype == "image/jpeg"
    assert arquivo.data == jpeg

    # sem prefixo data URL e sem nome -> nome padrao
    resposta2 = enviar_base64(client, png_com_moldura(), nome=None, prefixo="")
    assert resposta2.status_code == 201
    criada2 = resposta2.get_json()
    assert criada2["nome"] == f"imagem-{criada2['id'][:8]}.png"
    assert client.get("/api/imagens").get_json()["total"] == 2


def test_criar_imagem_com_nome_em_branco_usa_padrao(client):
    resposta = enviar_multipart(client, png_com_moldura(), nome="")
    assert resposta.status_code == 201
    criada = resposta.get_json()
    assert criada["nome"] == f"imagem-{criada['id'][:8]}.png"


def test_criar_imagem_validacoes(client):
    # JSON sem imagemBase64
    r = client.post("/api/imagens", json={"nome": "x.png"})
    assert r.status_code == 422
    erro = r.get_json()["erro"]
    assert erro["codigo"] == "VALIDACAO"
    assert "imagemBase64" in erro["detalhes"]["campos"]

    # base64 invalido
    r = client.post("/api/imagens", json={"imagemBase64": "%%%nao-e-base64%%%"})
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "BASE64_INVALIDO"

    # data URL sem ;base64
    r = client.post("/api/imagens", json={"imagemBase64": "data:image/png,abc"})
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "BASE64_INVALIDO"

    # base64 valido, mas nao e imagem
    r = client.post("/api/imagens", json={"imagemBase64": base64.b64encode(b"isto nao e imagem").decode()})
    assert r.status_code == 422
    assert r.get_json()["erro"]["codigo"] == "IMAGEM_INVALIDA"

    # nome com tipo errado
    r = client.post("/api/imagens", json={"imagemBase64": base64.b64encode(png_com_moldura()).decode(), "nome": 10})
    assert r.status_code == 422
    assert "nome" in r.get_json()["erro"]["detalhes"]["campos"]

    # JSON que nao e objeto
    r = client.post("/api/imagens", json=[1, 2, 3])
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "REQUISICAO_INVALIDA"

    # JSON malformado
    r = client.post("/api/imagens", data='{"imagemBase64": ', content_type="application/json")
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "JSON_INVALIDO"

    # content-type nao suportado
    r = client.post("/api/imagens", data="qualquer coisa", content_type="text/plain")
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "REQUISICAO_INVALIDA"

    # multipart sem o campo imagem
    r = client.post("/api/imagens", data={"outro": "valor"}, content_type="multipart/form-data")
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "REQUISICAO_INVALIDA"

    # multipart com bytes que nao sao imagem
    r = enviar_multipart(client, b"conteudo qualquer", nome="falso.png")
    assert r.status_code == 422
    assert r.get_json()["erro"]["codigo"] == "IMAGEM_INVALIDA"

    # nada foi persistido
    assert client.get("/api/imagens").get_json()["total"] == 0


def test_criar_imagem_formato_nao_suportado(client):
    imagem = Image.new("RGB", (8, 8), (1, 2, 3))
    buf = io.BytesIO()
    imagem.save(buf, format="PPM")
    r = enviar_multipart(client, buf.getvalue(), nome="teste.ppm")
    assert r.status_code == 415
    erro = r.get_json()["erro"]
    assert erro["codigo"] == "FORMATO_NAO_SUPORTADO"
    assert "PNG" in erro["detalhes"]["formatosAceitos"]


def test_criar_imagem_acima_do_limite_de_bytes(tmp_path):
    from editor import criar_app

    app_pequeno = criar_app(dir_dados=tmp_path / "dados-limite", max_bytes=1024)
    app_pequeno.config["TESTING"] = True
    client = app_pequeno.test_client()

    buf = io.BytesIO()
    Image.frombytes("RGB", (64, 64), os.urandom(64 * 64 * 3)).save(buf, format="PNG")
    grande = buf.getvalue()
    assert len(grande) > 1024

    r = enviar_multipart(client, grande, nome="grande.png")
    assert r.status_code == 413
    assert r.get_json()["erro"]["codigo"] == "ARQUIVO_MUITO_GRANDE"

    r = enviar_base64(client, grande, nome="grande.png")
    assert r.status_code == 413
    assert r.get_json()["erro"]["codigo"] == "ARQUIVO_MUITO_GRANDE"

    # uma imagem pequena passa normalmente
    r = enviar_multipart(client, png_com_moldura(8, 8), nome="pequena.png")
    assert r.status_code == 201


# -------------------------------------------------------------------- edicoes
def test_escala_cinza_gera_versao_e_arquivo(client):
    imagem = _criar_imagem(client, png_com_moldura(8, 8, fundo=(255, 0, 0), centro=(0, 255, 0)))

    r = _editar(client, imagem["id"], "escala_cinza")
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["id"] == imagem["id"]
    assert len(edicao["versaoId"]) == 32
    assert edicao["url"] == f"/api/versoes/{edicao['versaoId']}/arquivo"
    assert edicao["operacao"] == "escala_cinza"
    assert edicao["processadoEm"].endswith("Z")
    assert edicao["simulado"] is False
    assert edicao["motor"] == "pillow"
    assert edicao["numero"] == 1
    assert edicao["versaoBaseId"] is None
    assert (edicao["largura"], edicao["altura"]) == (8, 8)
    assert edicao["formato"] == "PNG"

    arquivo = client.get(edicao["url"])
    assert arquivo.status_code == 200
    assert arquivo.mimetype == "image/png"
    resultado = abrir_imagem(arquivo)
    assert resultado.mode == "L"
    assert resultado.size == (8, 8)
    assert resultado.getpixel((4, 4)) > resultado.getpixel((0, 0))

    versoes = client.get(f"/api/imagens/{imagem['id']}/versoes").get_json()
    assert versoes["imagemId"] == imagem["id"]
    assert versoes["total"] == 1
    assert versoes["versaoAtualId"] == edicao["versaoId"]
    assert versoes["versoes"][0]["id"] == edicao["versaoId"]
    assert versoes["versoes"][0]["operacao"] == "escala_cinza"
    assert versoes["versoes"][0]["url"] == edicao["url"]

    metadados = client.get(f"/api/imagens/{imagem['id']}").get_json()
    assert metadados["versaoAtualId"] == edicao["versaoId"]
    assert metadados["totalVersoes"] == 1
    assert len(metadados["versoes"]) == 1

    # o original permanece intacto
    original = abrir_imagem(client.get(imagem["url"]))
    assert original.mode == "RGB"
    assert original.getpixel((0, 0)) == (255, 0, 0)


def test_realcar_altera_pixels_e_preserva_dimensoes(client):
    dados = png_com_moldura(8, 8, fundo=(90, 90, 90), centro=(10, 200, 30))
    imagem = _criar_imagem(client, dados)
    original = abrir_imagem(client.get(imagem["url"]))

    r = _editar(client, imagem["id"], "realcar", {"intensidade": 3, "brilho": 1.2})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["simulado"] is False
    assert edicao["parametros"] == {"intensidade": 3.0, "brilho": 1.2}

    resultado = abrir_imagem(client.get(edicao["url"]))
    assert resultado.size == original.size
    assert resultado.mode == "RGB"
    assert list(resultado.getdata()) != list(original.getdata())

    # parametros fora da faixa
    r = _editar(client, imagem["id"], "realcar", {"intensidade": 99})
    assert r.status_code == 422
    assert "intensidade" in r.get_json()["erro"]["detalhes"]["campos"]

    r = _editar(client, imagem["id"], "realcar", {"brilho": "muito"})
    assert r.status_code == 422
    assert "brilho" in r.get_json()["erro"]["detalhes"]["campos"]

    # parametro desconhecido
    r = _editar(client, imagem["id"], "realcar", {"forca": 2})
    assert r.status_code == 422
    assert "forca" in r.get_json()["erro"]["detalhes"]["campos"]


def test_realcar_preserva_canal_alfa(client):
    dados = png_com_moldura(8, 8, fundo=(255, 0, 255, 128), centro=(10, 200, 30, 255), modo="RGBA")
    imagem = _criar_imagem(client, dados)
    r = _editar(client, imagem["id"], "realcar", {"intensidade": 2})
    assert r.status_code == 201
    resultado = abrir_imagem(client.get(r.get_json()["url"]))
    assert resultado.mode == "RGBA"
    assert resultado.getpixel((0, 0))[3] == 128
    assert resultado.getpixel((4, 4))[3] == 255


def test_rotacionar_90_graus_expande_canvas(client):
    imagem = _criar_imagem(client, png_com_moldura(8, 6))
    r = _editar(client, imagem["id"], "rotacionar", {"angulo": 90})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["parametros"] == {"angulo": 90.0, "expand": True}
    assert (edicao["largura"], edicao["altura"]) == (6, 8)
    resultado = abrir_imagem(client.get(edicao["url"]))
    assert resultado.size == (6, 8)
    assert resultado.mode == "RGBA"


def test_rotacionar_45_graus_tem_fundo_transparente(client):
    imagem = _criar_imagem(client, png_com_moldura(8, 8))
    r = _editar(client, imagem["id"], "rotacionar", {"angulo": 45})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["largura"] > 8 and edicao["altura"] > 8
    resultado = abrir_imagem(client.get(edicao["url"]))
    assert resultado.getpixel((0, 0))[3] == 0
    assert resultado.getpixel((resultado.width // 2, resultado.height // 2))[3] == 255


def test_rotacionar_sem_expand_e_validacoes(client):
    imagem = _criar_imagem(client)

    r = _editar(client, imagem["id"], "rotacionar", {"angulo": -30, "expand": False})
    assert r.status_code == 201
    edicao = r.get_json()
    assert edicao["parametros"] == {"angulo": -30.0, "expand": False}
    assert (edicao["largura"], edicao["altura"]) == (8, 8)

    r = _editar(client, imagem["id"], "rotacionar", {})
    assert r.status_code == 422
    assert "angulo" in r.get_json()["erro"]["detalhes"]["campos"]

    r = _editar(client, imagem["id"], "rotacionar", {"angulo": 400})
    assert r.status_code == 422
    assert "angulo" in r.get_json()["erro"]["detalhes"]["campos"]

    r = _editar(client, imagem["id"], "rotacionar", {"angulo": 10, "expand": "sim"})
    assert r.status_code == 422
    assert "expand" in r.get_json()["erro"]["detalhes"]["campos"]


def test_redimensionar(client):
    imagem = _criar_imagem(client, png_com_moldura(8, 8))
    imagem_id = imagem["id"]

    # apenas largura -> altura proporcional
    r = _editar(client, imagem_id, "redimensionar", {"largura": 16})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert (edicao["largura"], edicao["altura"]) == (16, 16)
    assert edicao["parametros"] == {"largura": 16, "altura": 16, "manterProporcao": True}
    assert abrir_imagem(client.get(edicao["url"])).size == (16, 16)

    # apenas altura -> largura proporcional
    r = _editar(client, imagem_id, "redimensionar", {"altura": 4})
    assert r.status_code == 201
    assert (r.get_json()["largura"], r.get_json()["altura"]) == (4, 4)

    # ambas sem manterProporcao -> exato (aplica sobre a ultima versao 4x4 -> 10x6)
    r = _editar(client, imagem_id, "redimensionar", {"largura": 10, "altura": 6})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert (edicao["largura"], edicao["altura"]) == (10, 6)
    assert edicao["parametros"] == {"largura": 10, "altura": 6, "manterProporcao": False}

    # ambas com manterProporcao -> cabe dentro da caixa
    r = _editar(client, imagem_id, "redimensionar", {"largura": 20, "altura": 8, "manterProporcao": True})
    assert r.status_code == 201, r.get_json()
    assert (r.get_json()["largura"], r.get_json()["altura"]) == (13, 8)

    # validacoes
    r = _editar(client, imagem_id, "redimensionar", {})
    assert r.status_code == 422
    campos = r.get_json()["erro"]["detalhes"]["campos"]
    assert "largura" in campos or "altura" in campos

    r = _editar(client, imagem_id, "redimensionar", {"largura": 0})
    assert r.status_code == 422
    assert "largura" in r.get_json()["erro"]["detalhes"]["campos"]

    r = _editar(client, imagem_id, "redimensionar", {"largura": 10.5})
    assert r.status_code == 422

    r = _editar(client, imagem_id, "redimensionar", {"largura": 5000})
    assert r.status_code == 422

    r = _editar(client, imagem_id, "redimensionar", {"largura": "grande"})
    assert r.status_code == 422


def test_remover_fundo_flood_fill_pelos_cantos(client):
    # borda 2px magenta, miolo 4x4 verde; o pixel (3,3) tambem e magenta, mas esta
    # cercado de verde -> NAO e conectado aos cantos e deve permanecer opaco
    img = Image.new("RGB", (8, 8), (255, 0, 255))
    for y in range(2, 6):
        for x in range(2, 6):
            img.putpixel((x, y), (10, 200, 30))
    img.putpixel((3, 3), (255, 0, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    imagem = _criar_imagem(client, buf.getvalue())
    r = _editar(client, imagem["id"], "remover_fundo", {"tolerancia": 10})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["simulado"] is True
    assert edicao["motor"] == "pillow"
    assert edicao["operacao"] == "remover_fundo"
    assert edicao["parametros"]["tolerancia"] == 10
    assert edicao["parametros"]["pixelsRemovidos"] == 48
    assert edicao["parametros"]["percentualRemovido"] == 75.0
    assert "simulada" in edicao["descricao"]

    resultado = abrir_imagem(client.get(edicao["url"]))
    assert resultado.mode == "RGBA"
    assert resultado.size == (8, 8)
    # fundo conectado aos cantos -> transparente
    for ponto in [(0, 0), (7, 0), (0, 7), (7, 7), (1, 4), (4, 1), (0, 4), (4, 0)]:
        assert resultado.getpixel(ponto)[3] == 0, ponto
    # miolo verde (inclusive os cantos do bloco 4x4) -> opaco e com a cor original
    for ponto in [(2, 2), (5, 5), (2, 5), (4, 4)]:
        assert resultado.getpixel(ponto) == (10, 200, 30, 255), ponto
    # magenta ilhado dentro do miolo -> continua opaco
    assert resultado.getpixel((3, 3)) == (255, 0, 255, 255)


def test_remover_fundo_com_cor_referencia_e_tolerancia(client):
    # fundo com leve variacao de cor: (250,0,250) cercado por borda (255,0,255)
    img = Image.new("RGB", (8, 8), (255, 0, 255))
    for y in range(2, 6):
        for x in range(2, 6):
            img.putpixel((x, y), (10, 200, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    imagem = _criar_imagem(client, buf.getvalue())

    # tolerancia 0 com cor de referencia explicita -> borda exata removida
    r = _editar(client, imagem["id"], "remover_fundo", {"tolerancia": 0, "cor_referencia": "#FF00FF"})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["parametros"]["cor_referencia"] == "#ff00ff"
    assert edicao["parametros"]["pixelsRemovidos"] == 48

    # cor de referencia diferente do fundo -> nada removido
    r = _editar(client, imagem["id"], "remover_fundo", {"cor_referencia": "#000000"})
    assert r.status_code == 201
    assert r.get_json()["parametros"]["pixelsRemovidos"] == 0
    assert r.get_json()["parametros"]["percentualRemovido"] == 0.0

    # validacoes
    r = _editar(client, imagem["id"], "remover_fundo", {"cor_referencia": "magenta"})
    assert r.status_code == 422
    assert "cor_referencia" in r.get_json()["erro"]["detalhes"]["campos"]

    r = _editar(client, imagem["id"], "remover_fundo", {"tolerancia": 300})
    assert r.status_code == 422
    assert "tolerancia" in r.get_json()["erro"]["detalhes"]["campos"]


def _forcar_sem_opencv(monkeypatch):
    monkeypatch.setattr(processamento, "OPENCV_DISPONIVEL", False)
    monkeypatch.setattr(processamento, "cv2", None)
    monkeypatch.setattr(processamento, "np", None)


@pytest.mark.parametrize("estilo", ["pintura", "cartoon", "suave"])
def test_filtro_ia_fallback_pillow_sem_opencv(client, monkeypatch, estilo):
    imagem = _criar_imagem(client, png_com_moldura(16, 16, fundo=(200, 120, 40), centro=(20, 90, 220)))

    _forcar_sem_opencv(monkeypatch)
    r = _editar(client, imagem["id"], "filtro_ia", {"estilo": estilo})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["simulado"] is True
    assert edicao["motor"] == "pillow"
    assert edicao["parametros"] == {"estilo": estilo}
    assert (edicao["largura"], edicao["altura"]) == (16, 16)
    resultado = abrir_imagem(client.get(edicao["url"]))
    assert resultado.size == (16, 16)

    # determinismo: repetir a mesma operacao sobre a mesma versao base gera os mesmos bytes
    r2 = _editar(client, imagem["id"], "filtro_ia", {"estilo": estilo}, versaoBaseId=edicao["versaoId"])
    assert r2.status_code == 201
    r3 = _editar(client, imagem["id"], "filtro_ia", {"estilo": estilo}, versaoBaseId=edicao["versaoId"])
    assert r3.status_code == 201
    assert client.get(r2.get_json()["url"]).data == client.get(r3.get_json()["url"]).data


@pytest.mark.skipif(not processamento.OPENCV_DISPONIVEL, reason="OpenCV nao instalado neste ambiente")
@pytest.mark.parametrize("estilo", ["pintura", "cartoon", "suave"])
def test_filtro_ia_usa_opencv_quando_disponivel(client, estilo):
    imagem = _criar_imagem(client, png_com_moldura(16, 16, fundo=(200, 120, 40), centro=(20, 90, 220)))
    r = _editar(client, imagem["id"], "filtro_ia", {"estilo": estilo})
    assert r.status_code == 201, r.get_json()
    edicao = r.get_json()
    assert edicao["simulado"] is False
    assert edicao["motor"] == "opencv"
    assert edicao["parametros"] == {"estilo": estilo}
    resultado = abrir_imagem(client.get(edicao["url"]))
    assert resultado.size == (16, 16)
    assert resultado.mode == "RGB"


def test_filtro_ia_estilo_invalido(client):
    imagem = _criar_imagem(client)
    r = _editar(client, imagem["id"], "filtro_ia", {"estilo": "aquarela"})
    assert r.status_code == 422
    assert "estilo" in r.get_json()["erro"]["detalhes"]["campos"]

    # sem parametros usa o estilo padrao "pintura"
    r = _editar(client, imagem["id"], "filtro_ia")
    assert r.status_code == 201, r.get_json()
    assert r.get_json()["parametros"] == {"estilo": "pintura"}
