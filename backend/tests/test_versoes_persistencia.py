"""Testes de encadeamento de versoes, erros de edicao e persistencia em disco."""

import json

from conftest import abrir_imagem, enviar_multipart, png_com_moldura

from editor import criar_app


def _criar(client):
    r = enviar_multipart(client, png_com_moldura(8, 8), nome="base.png")
    assert r.status_code == 201
    return r.get_json()


def _editar(client, imagem_id, operacao, parametros=None, **extras):
    corpo = {"operacao": operacao}
    if parametros is not None:
        corpo["parametros"] = parametros
    corpo.update(extras)
    return client.post(f"/api/imagens/{imagem_id}/editar", json=corpo)


def test_versoes_encadeadas_e_ramificacao_com_versao_base(client):
    imagem = _criar(client)
    imagem_id = imagem["id"]

    v1 = _editar(client, imagem_id, "escala_cinza").get_json()
    assert v1["numero"] == 1 and v1["versaoBaseId"] is None

    # sem versaoBaseId -> aplica sobre a ultima versao (v1, em escala de cinza)
    v2 = _editar(client, imagem_id, "realcar", {"intensidade": 2}).get_json()
    assert v2["numero"] == 2 and v2["versaoBaseId"] == v1["versaoId"]
    assert abrir_imagem(client.get(v2["url"])).mode == "RGB"

    # versaoBaseId apontando para v1 -> nova ramificacao a partir de v1
    v3 = _editar(client, imagem_id, "escala_cinza", versaoBaseId=v1["versaoId"]).get_json()
    assert v3["numero"] == 3 and v3["versaoBaseId"] == v1["versaoId"]
    assert client.get(v3["url"]).data == client.get(v1["url"]).data  # operacao deterministica

    # a partir daqui, a versao atual e a v3 (cinza); redimensionar mantem modo L e amplia
    v4 = _editar(client, imagem_id, "redimensionar", {"largura": 16}).get_json()
    assert v4["numero"] == 4 and v4["versaoBaseId"] == v3["versaoId"]
    assert (v4["largura"], v4["altura"]) == (16, 16)
    assert abrir_imagem(client.get(v4["url"])).mode == "L"

    versoes = client.get(f"/api/imagens/{imagem_id}/versoes").get_json()
    assert versoes["total"] == 4
    assert versoes["versaoAtualId"] == v4["versaoId"]
    assert [v["numero"] for v in versoes["versoes"]] == [1, 2, 3, 4]
    assert [v["operacao"] for v in versoes["versoes"]] == [
        "escala_cinza",
        "realcar",
        "escala_cinza",
        "redimensionar",
    ]
    assert all(v["url"] == f"/api/versoes/{v['id']}/arquivo" for v in versoes["versoes"])

    metadados = client.get(f"/api/imagens/{imagem_id}").get_json()
    assert metadados["totalVersoes"] == 4
    assert metadados["versaoAtualId"] == v4["versaoId"]
    assert len(metadados["versoes"]) == 4

    # todas as versoes continuam acessiveis
    for v in versoes["versoes"]:
        arquivo = client.get(v["url"])
        assert arquivo.status_code == 200
        assert arquivo.mimetype == "image/png"


def test_editar_erros(client):
    imagem = _criar(client)
    imagem_id = imagem["id"]

    # imagem inexistente / id malformado
    r = client.post("/api/imagens/nao-existe/editar", json={"operacao": "escala_cinza"})
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "IMAGEM_NAO_ENCONTRADA"

    r = client.post("/api/imagens/" + "0" * 32 + "/editar", json={"operacao": "escala_cinza"})
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "IMAGEM_NAO_ENCONTRADA"

    # operacao ausente / desconhecida
    r = client.post(f"/api/imagens/{imagem_id}/editar", json={})
    assert r.status_code == 422
    assert "operacao" in r.get_json()["erro"]["detalhes"]["campos"]

    r = _editar(client, imagem_id, "inverter_cores")
    assert r.status_code == 422
    erro = r.get_json()["erro"]
    assert erro["codigo"] == "VALIDACAO"
    assert "remover_fundo" in erro["detalhes"]["campos"]["operacao"]

    # parametros com tipo errado
    r = _editar(client, imagem_id, "realcar", ["intensidade"])
    assert r.status_code == 422
    assert "parametros" in r.get_json()["erro"]["detalhes"]["campos"]

    # versaoBaseId inexistente ou de outra imagem
    r = _editar(client, imagem_id, "escala_cinza", versaoBaseId="a" * 32)
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "VERSAO_NAO_ENCONTRADA"

    outra = _criar(client)
    v_outra = _editar(client, outra["id"], "escala_cinza").get_json()
    r = _editar(client, imagem_id, "escala_cinza", versaoBaseId=v_outra["versaoId"])
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "VERSAO_NAO_ENCONTRADA"

    # corpo invalido
    r = client.post(f"/api/imagens/{imagem_id}/editar", data="texto", content_type="text/plain")
    assert r.status_code == 400
    assert r.get_json()["erro"]["codigo"] == "REQUISICAO_INVALIDA"

    # nenhuma versao foi criada pelas tentativas com erro
    assert client.get(f"/api/imagens/{imagem_id}/versoes").get_json()["total"] == 0


def test_recursos_inexistentes_e_rotas(client):
    assert client.get("/api/imagens/abc").status_code == 404
    r = client.get("/api/imagens/" + "f" * 32 + "/arquivo")
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "IMAGEM_NAO_ENCONTRADA"
    r = client.get("/api/versoes/" + "f" * 32 + "/arquivo")
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "VERSAO_NAO_ENCONTRADA"

    r = client.get("/api/nao-existe")
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "ROTA_NAO_ENCONTRADA"

    r = client.delete("/api/health")
    assert r.status_code == 405
    assert r.get_json()["erro"]["codigo"] == "METODO_NAO_PERMITIDO"


def test_arquivo_ausente_no_disco_retorna_404(client, dir_dados):
    imagem = _criar(client)
    caminho = dir_dados / "arquivos" / f"{imagem['id']}_original.png"
    assert caminho.is_file()
    caminho.unlink()

    r = client.get(imagem["url"])
    assert r.status_code == 404
    assert r.get_json()["erro"]["codigo"] == "ARQUIVO_NAO_ENCONTRADO"


def test_persistencia_em_json_e_recarga_da_aplicacao(tmp_path):
    dir_dados = tmp_path / "dados-persistidos"
    app1 = criar_app(dir_dados=dir_dados)
    app1.config["TESTING"] = True
    client1 = app1.test_client()

    imagem = _criar(client1)
    v1 = _editar(client1, imagem["id"], "remover_fundo", {"tolerancia": 20}).get_json()
    bytes_v1 = client1.get(v1["url"]).data

    arquivo_json = dir_dados / "imagens.json"
    assert arquivo_json.is_file()
    conteudo = json.loads(arquivo_json.read_text(encoding="utf-8"))
    assert len(conteudo["imagens"]) == 1
    assert len(conteudo["versoes"]) == 1
    assert conteudo["imagens"][0]["id"] == imagem["id"]
    assert conteudo["imagens"][0]["versaoAtualId"] == v1["versaoId"]
    assert conteudo["versoes"][0]["operacao"] == "remover_fundo"
    assert (dir_dados / "arquivos" / f"{imagem['id']}_original.png").is_file()
    assert (dir_dados / "arquivos" / f"{v1['versaoId']}.png").is_file()

    # nova instancia da aplicacao lendo o mesmo diretorio
    app2 = criar_app(dir_dados=dir_dados)
    app2.config["TESTING"] = True
    client2 = app2.test_client()

    lista = client2.get("/api/imagens").get_json()
    assert lista["total"] == 1
    assert lista["imagens"][0]["totalVersoes"] == 1

    metadados = client2.get(f"/api/imagens/{imagem['id']}").get_json()
    assert metadados["versaoAtualId"] == v1["versaoId"]
    assert metadados["versoes"][0]["id"] == v1["versaoId"]

    assert client2.get(imagem["url"]).data == client1.get(imagem["url"]).data
    assert client2.get(v1["url"]).data == bytes_v1

    # e possivel continuar editando a partir da versao persistida
    v2 = _editar(client2, imagem["id"], "realcar").get_json()
    assert v2["numero"] == 2
    assert v2["versaoBaseId"] == v1["versaoId"]

    # diretorio sem dados: comeca vazio e cria o imagens.json
    vazio = tmp_path / "dados-vazios"
    app3 = criar_app(dir_dados=vazio)
    app3.config["TESTING"] = True
    client3 = app3.test_client()
    assert client3.get("/api/imagens").get_json()["total"] == 0
    assert (vazio / "imagens.json").is_file()


def test_json_persistido_nao_contem_caminhos_absolutos(tmp_path):
    dir_dados = tmp_path / "dados-relativos"
    app = criar_app(dir_dados=dir_dados)
    app.config["TESTING"] = True
    client = app.test_client()
    imagem = _criar(client)
    _editar(client, imagem["id"], "escala_cinza")

    conteudo = json.loads((dir_dados / "imagens.json").read_text(encoding="utf-8"))
    for registro in conteudo["imagens"] + conteudo["versoes"]:
        assert registro["arquivo"].startswith("arquivos/")
        assert str(dir_dados) not in registro["arquivo"]
        assert str(dir_dados) not in registro["url"]
