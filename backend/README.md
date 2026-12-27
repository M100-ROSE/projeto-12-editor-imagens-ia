# Editor de Imagens com IA - Backend

Flask backend para editor de imagens com IA (simulado).

## Stack

- Framework: Flask + Flask-CORS
- Persistence: JSON local in diretorio `dados/`
- Dependencies: Pillow, gunicorn

## Endpoints

| Metodo | Rota | Descricao |
|--------|------|-----------|
| GET | `/api/health` | Status da API |
| POST | `/api/imagens` | Upload de imagem (multipart/form-data) |
| GET | `/api/imagens` | Listar imagens |
| GET | `/api/imagens/<id>` | Ver imagem especifica |
| POST | `/api/imagens/<id>/edit` | Aplicar filtros (cinza, realcar, etc.) |
| GET | `/api/imagens/<id>/versoes` | Listar versoes da imagem |

## Como rodar

```bash
# 1. Instale as dependencias
pip install -r requirements.txt

# 2. Inicie o servidor (modo desenvolvimento)
python run.py
# 3. Ou em producao com gunicorn
gunicorn --bind 0.0.0.0:5000 run:app
```

## Persistence

As imagens e seus metadados sao armazenados localmente em `dados/` no mesmo diretorio do backend.