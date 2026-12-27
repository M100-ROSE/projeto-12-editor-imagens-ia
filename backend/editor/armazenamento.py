"""Persistencia em JSON local (dados/imagens.json) + arquivos em dados/arquivos/."""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path

VERSAO_ESQUEMA = 1


class Armazenamento:
    """Guardam metadados de imagens/versoes em memoria e em disco (escrita atomica)."""

    def __init__(self, dir_dados: str | os.PathLike):
        self.dir_dados = Path(dir_dados).resolve()
        self.dir_arquivos = self.dir_dados / "arquivos"
        self.arquivo_json = self.dir_dados / "imagens.json"
        self._trava = threading.RLock()
        self._dados = {"versao": VERSAO_ESQUEMA, "imagens": [], "versoes": []}

    # ------------------------------------------------------------ ciclo de vida
    def carregar(self) -> "Armazenamento":
        with self._trava:
            self.dir_arquivos.mkdir(parents=True, exist_ok=True)
            if self.arquivo_json.exists():
                bruto = json.loads(self.arquivo_json.read_text(encoding="utf-8"))
                self._dados = {
                    "versao": VERSAO_ESQUEMA,
                    "imagens": list(bruto.get("imagens") or []),
                    "versoes": list(bruto.get("versoes") or []),
                }
            else:
                self._dados = {"versao": VERSAO_ESQUEMA, "imagens": [], "versoes": []}
                self._salvar()
        return self

    def _salvar(self) -> None:
        self.dir_dados.mkdir(parents=True, exist_ok=True)
        temporario = self.arquivo_json.with_name(f"{self.arquivo_json.name}.{os.getpid()}.tmp")
        temporario.write_text(
            json.dumps(self._dados, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporario, self.arquivo_json)

    # ----------------------------------------------------------------- arquivos
    def caminho_arquivo(self, registro: dict) -> Path:
        """Resolve o caminho fisico de um registro garantindo que fica dentro de dir_dados."""
        base = self.dir_dados.resolve()
        caminho = (base / registro["arquivo"]).resolve()
        if not caminho.is_relative_to(base):
            raise ValueError("Caminho de arquivo invalido no armazenamento.")
        return caminho

    def salvar_arquivo(self, nome_relativo: str, conteudo: bytes) -> Path:
        base = self.dir_dados.resolve()
        caminho = (base / nome_relativo).resolve()
        if not caminho.is_relative_to(base):
            raise ValueError("Caminho de arquivo invalido.")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo)
        return caminho

    # ----------------------------------------------------------------- imagens
    def listar_imagens(self) -> list[dict]:
        with self._trava:
            return copy.deepcopy(self._dados["imagens"])

    def obter_imagem(self, imagem_id: str) -> dict | None:
        with self._trava:
            for imagem in self._dados["imagens"]:
                if imagem["id"] == imagem_id:
                    return copy.deepcopy(imagem)
        return None

    def inserir_imagem(self, registro: dict) -> None:
        with self._trava:
            self._dados["imagens"].append(copy.deepcopy(registro))
            self._salvar()

    # ---------------------------------------------------------------- versoes
    def versoes_da_imagem(self, imagem_id: str) -> list[dict]:
        with self._trava:
            versoes = [v for v in self._dados["versoes"] if v["imagemId"] == imagem_id]
            versoes.sort(key=lambda v: v["numero"])
            return copy.deepcopy(versoes)

    def obter_versao(self, versao_id: str) -> dict | None:
        with self._trava:
            for versao in self._dados["versoes"]:
                if versao["id"] == versao_id:
                    return copy.deepcopy(versao)
        return None

    def registrar_versao(self, versao: dict) -> None:
        """Adiciona a versao e atualiza a imagem correspondente numa unica gravacao."""
        with self._trava:
            imagem = next((i for i in self._dados["imagens"] if i["id"] == versao["imagemId"]), None)
            if imagem is None:
                raise KeyError(f"Imagem {versao['imagemId']} nao existe.")
            self._dados["versoes"].append(copy.deepcopy(versao))
            imagem["versaoAtualId"] = versao["id"]
            imagem["totalVersoes"] = int(imagem.get("totalVersoes", 0)) + 1
            self._salvar()
