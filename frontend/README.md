# Frontend - Editor de Imagens com IA

## O que mudou

- Estrutura HTML atualizada com IDs consistentes e controles de operações
- Lógica JavaScript reescrita para corrigir erros de referência e melhorar o fluxo de versão
- Design responsivo mantido com CSS atualizado

## Arquivos tocados

- `frontend/index.html`: Estrutura completa da aplicação
- `frontend/app.js`: Lógica da aplicação (upload, edição, versões, operações)
- `frontend/style.css`: Estilos responsivos para todos os elementos
- `frontend/Dockerfile`: Imagem Docker para servir o frontend via nginx

## Como visualizar/testar

1. Inicie o backend Flask:
   ```bash
   cd backend && python run.py
   ```
   O servidor ficará disponível em http://localhost:5000

2. Inicie o frontend:
   ```bash
   cd frontend && npx serve
   ```
   O frontend será servido em http://localhost:8080 (ou outro porta conforme o servidor HTTP)

3. Acesse a aplicação e:
   - Faça upload de imagem via arrastar/soltar ou seletor de arquivo
   - Use as operações no painel (remover fundo, escala de cinza, realçar, rotacionar, redimensionar, filtro IA)
   - Veja o histórico de versões em "Galeria" > "Versões da Imagem Atual"
   - Baixe a versão atual com "Download Atual"

## Dependência de backend

- O frontend espera o backend rodando em http://localhost:5000
- Caso o backend não esteja disponível, a aplicação mostra aviso no console e continua com funcionalidade limitada (carregamento de imagem local, mas sem operações backend)
- O fallback é implementado no código JavaScript (fetch com tratamento de erro)