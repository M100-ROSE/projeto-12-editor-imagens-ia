# Editor de Imagens com IA - Frontend (nginx)
FROM nginx:alpine

WORKDIR /usr/share/nginx/html

# Copia os arquivos estáticos do frontend
COPY index.html style.css app.js ./

# Configuração nginx padrão (serve arquivos estáticos em :80)
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]