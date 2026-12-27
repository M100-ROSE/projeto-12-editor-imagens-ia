import io
import sys
from pathlib import Path

import pytest
from PIL import Image

RAIZ_BACKEND = Path(__file__).resolve().parents[1]
if str(RAIZ_BACKEND) not in sys.path:
    sys.path.insert(0, str(RAIZ_BACKEND))

from editor import criar_app  # noqa: E402


@pytest.fixture
def dir_dados(tmp_path):
    return tmp_path / "dados"


@pytest.fixture
def app(dir_dados):
    aplicacao = criar_app(dir_dados=dir_dados)
    aplicacao.config["TESTING"] = True
    return aplicacao


@pytest.fixture
def client(app):
    return app.test_client()


def png_com_moldura(largura=8, altura=8, fundo=(255, 0, 255), centro=(10, 200, 30), formato="PNG", modo="RGB"):
    """Imagem com borda de 2px na cor de fundo e miolo na cor do centro."""
    img = Image.new(modo, (largura, altura), fundo)
    for y in range(altura // 4, altura - altura // 4):
        for x in range(largura // 4, largura - largura // 4):
            img.putpixel((x, y), centro)
    buf = io.BytesIO()
    img.save(buf, format=formato)
    return buf.getvalue()


def enviar_multipart(client, dados, nome="teste.png", campo="imagem"):
    return client.post(
        "/api/imagens",
        data={campo: (io.BytesIO(dados), nome)},
        content_type="multipart/form-data",
    )


def enviar_base64(client, dados, nome=None, prefixo="data:image/png;base64,"):
    import base64

    corpo = {"imagemBase64": prefixo + base64.b64encode(dados).decode("ascii")}
    if nome is not None:
        corpo["nome"] = nome
    return client.post("/api/imagens", json=corpo)


def abrir_imagem(resposta):
    return Image.open(io.BytesIO(resposta.data))
