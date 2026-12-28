# Projeto 12 — Editor de Imagens com IA

Frontend e backend para editor de imagens com filtros e operações de processamento, usando Flask no backend e HTML/CSS/JS no frontend.

> **Aviso sobre a IA:** a IA deste projeto é **simulada** — não há modelo de IA generativa nem chamada a API/serviço externo. O `filtro_ia` usa apenas filtros clássicos e determinísticos do OpenCV (`stylization`, `edgePreservingFilter`, `bilateralFilter`) quando o pacote opcional `opencv-python-headless` está instalado, ou um fallback com filtros do Pillow; `remover_fundo` é um flood-fill simulado a partir dos cantos; as demais operações (escala de cinza, realçar, rotacionar, redimensionar) são processamento clássico com Pillow. A mesma entrada e os mesmos parâmetros geram sempre a mesma saída.

## Stack

- Backend: Flask + Python + Pillow (porta 5000)
- Frontend: HTML/CSS/JS (porta 8080)
- Processamento de imagem: Pillow (escala de cinza, realce, rotação, redimensionamento etc.) + OpenCV opcional para o filtro de estilização; `remover_fundo` simulado com flood-fill

## Estrutura de pastas

```
projeto-12-editor-imagens-ia/
├── backend/           # Flask + Python + Pillow (porta 5000)
├── frontend/          # HTML/CSS/JS (porta 8080)
├── README.md
├── docker-compose.yml
└── .gitignore
```

## Como rodar o backend

```bash
cd backend
pip install -r requirements.txt
python run.py
# ou
gunicorn --bind 0.0.0.0:5000 run:app
```

O backend fica disponível em http://localhost:5000

## Como rodar o frontend

```bash
cd frontend
# Servir arquivos estaticos
python -m http.server 8080
```

O frontend fica disponivel em http://localhost:8080

## Via Docker

```bash
docker compose up --build
```

Serviços:
- `backend` — porta 5000 (mapped to 5000)
- `frontend` — porta 8080 (mapped to 8080)

## Variáveis de ambiente

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `PORT` | `5000` | Porta do backend Flask |

## O que foi testado

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

Resultado verificado neste ambiente: **29 testes, 0 falhas** com OpenCV disponível (e **26 passed, 3 skipped** com `EDITOR_SEM_OPENCV=1`, exercitando o fallback Pillow). Os testes em `backend/tests/test_api.py` e `backend/tests/test_versoes_persistencia.py` cobrem health/capacidades, upload multipart e base64, operações (incluindo validações), versões/ramificações, persistência em disco, `filtro_ia` e o `remover_fundo` simulado (flood-fill).

## Links

- README do backend: `backend/README.md`
- README do frontend: `frontend/README.md`

## Post-commit hook

Configurado para fazer `git push origin HEAD` automaticamente após cada commit.