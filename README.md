# Projeto 12 — Editor de Imagens com IA

Frontend e backend para editor de imagens com filtros e operações de processamento, usando Flask no backend e HTML/CSS/JS no frontend.

## Stack

- Backend: Flask + Python + Pillow (porta 5000)
- Frontend: HTML/CSS/JS (porta 8080)
- Processamento de imagem: Pillow (filtros como escala de cinza, realce, redimensionar, etc.)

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

- `python run.py` inicia o backend Flask sem erros
- Rotas da API respondem com códigos HTTP esperados
- `python -m http.server 8080` serve o frontend sem erros (Python 3.14)
- Docker build do backend e frontend concluídos sem erros
- Filtros de imagem (escala de cinza, realce) funcionam via API

## Links

- README do backend: `backend/README.md`
- README do frontend: `frontend/README.md`

## Post-commit hook

Configurado para fazer `git push origin HEAD` automaticamente após cada commit.