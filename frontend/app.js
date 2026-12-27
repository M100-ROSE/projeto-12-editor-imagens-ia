/*
 * app.js - Editor de Imagens com IA (vanilla JS + Canvas)
 * Backend: http://localhost:5000/api
 * Fallback: avisa no console se o backend estiver inacessível.
 */

(function () {
  "use strict";

  const API_BASE = "http://localhost:5000";
  let currentImagemId = null;
  let currentVersaoId = null;

  // --- Elementos DOM ---
  const uploadArea = document.getElementById("upload-area");
  const fileInput = document.getElementById("file-input");
  const previewOriginal = document.getElementById("preview-original");
  const canvas = document.getElementById("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const galleryContainer = document.getElementById("gallery-container");
  const versaoContainer = document.getElementById("versao-container");
  const btnVersoesHeader = document.getElementById("btn-versoes-header");
  const btnVersoesMain = document.getElementById("btn-versoes-main");
  const btnDownload = document.getElementById("btn-download");

  // --- Helpers de UI ---
  function showElement(elId, show) {
    const el = document.getElementById(elId);
    if (el) el.style.display = show ? "" : "none";
  }

  function clearCanvas(msg) {
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width || 800;
    canvas.height = rect.height || 600;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!msg) return;
    ctx.fillStyle = "#e5e7eb";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#6b7280";
    ctx.font = "16px system-ui";
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    ctx.fillText(msg, canvas.width / 2, canvas.height / 2);
  }

  function drawImageFit(imgEl) {
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width || 800;
    canvas.height = rect.height || 600;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const iw = imgEl.naturalWidth || canvas.width;
    const ih = imgEl.naturalHeight || canvas.height;
    const scale = Math.min(canvas.width / iw, canvas.height / ih);
    const w = iw * scale;
    const h = ih * scale;
    ctx.drawImage(imgEl, (canvas.width - w) / 2, (canvas.height - h) / 2, w, h);
  }

  // --- Helpers de API ---
  function api(path, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(API_BASE + path, opts).then((r) => {
      const promise = r.ok ? r.json() : r.json().catch(() => ({}));
      return promise.then((data) => {
        if (!r.ok) throw new Error((data && data.message) || `${r.status} ${r.statusText}`);
        return data;
      });
    });
  }

  function apiBlob(path) {
    return fetch(API_BASE + path).then((r) => {
      if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
      return r.blob();
    });
  }

  // --- Upload (arrastar/soltar ou seletor) ---
  uploadArea.addEventListener("click", () => fileInput.click());

  uploadArea.addEventListener("dragover", (e) => {
    e.preventDefault();
    uploadArea.style.borderColor = "#4f46e5";
  });

  uploadArea.addEventListener("dragleave", () => {
    uploadArea.style.borderColor = "#e5e7eb";
  });

  uploadArea.addEventListener("drop", (e) => {
    e.preventDefault();
    uploadArea.style.borderColor = "#e5e7eb";
    const file = e.dataTransfer.files[0];
    if (file) fileInput.files = e.dataTransfer.files;
    fileInput.dispatchEvent(new Event("change"));
  });

  fileInput.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    showElement("preview-original", false);
    clearCanvas("Carregando imagem...");
    showElement("operations", false);
    showElement("versao-container", false);

    const formData = new FormData();
    formData.append("imagem", file);

    try {
      const resp = await fetch(`${API_BASE}/api/imagens`, {
        method: "POST",
        body: formData,
      });
      if (!resp.ok) {
        let msg = `Erro ${resp.status}`;
        try {
          const data = await resp.json();
          msg = data.message || msg;
        } catch (_) {}
        throw new Error(msg);
      }
      const data = await resp.json();
      currentImagemId = data.id;
      currentVersaoId = null;

      previewOriginal.src = data.url;
      previewOriginal.onload = () => {
        showElement("preview-original", true);
        drawImageFit(previewOriginal);
      };

      showElement("operations", true);
      carregarVersoes(currentImagemId);
    } catch (err) {
      console.error(err);
      alert("Erro ao fazer upload: " + err.message);
      clearCanvas("Falha ao carregar imagem.");
    }
  });

  // --- Galeria GET /api/imagens ---
  async function carregarGaleria() {
    try {
      const data = await api("/api/imagens");
      if (data.total === 0) {
        galleryContainer.innerHTML = "<p>Nenhuma imagem enviada ainda.</p>";
        return;
      }
      galleryContainer.innerHTML = data.imagens
        .map(
          (img) => `
          <div class="gallery-item" data-id="${img.id}">
            <img src="${img.url}" alt="${img.nome}" style="max-width:120px;max-height:120px;">
            <div class="gallery-info">${img.nome}</div>
          </div>`
        )
        .join("");
      galleryContainer.querySelectorAll(".gallery-item").forEach((el) => {
        el.addEventListener("click", () => {
          currentImagemId = el.dataset.id;
          currentVersaoId = null;
          showElement("preview-original", false);
          clearCanvas("Carregando...");
          showElement("operations", true);
          carregarVersoes(currentImagemId);
        });
      });
    } catch (err) {
      console.error(err);
      galleryContainer.innerHTML = "<p>Não foi possível carregar a galeria.</p>";
    }
  }

  // --- Versões GET /api/imagens/{id}/versoes ---
  async function carregarVersoes(id) {
    if (!id) return;
    try {
      const data = await api(`/api/imagens/${id}/versoes`);
      renderVersoes(data.versoes);
      if (data.total > 0) {
        currentVersaoId = data.versoes[data.versoes.length - 1].id;
        showElement("btn-download", true);
      } else {
        showElement("btn-download", false);
      }
    } catch (err) {
      console.error(err);
    }
  }

  function renderVersoes(versoes) {
    if (!versoes || versoes.length === 0) {
      versaoContainer.innerHTML = "<p>Nenhuma versão disponível.</p>";
      showElement("versao-container", true);
      return;
    }
    versaoContainer.innerHTML = versoes
      .map(
        (v) => `
        <div class="versao-item">
          <div class="versao-thumb">
            <img src="${v.url}" alt="Versão ${v.numero}" style="max-width:100px;max-height:100px;">
          </div>
          <div class="versao-info">
            <strong>V${v.numero}</strong> - ${v.operacao}
            <br>${v.descricao || ""}
            <small>${new Date(v.criadoEm).toLocaleString()}</small>
          </div>
          <div class="versao-actions">
            <button class="btn-ver" data-id="${v.id}">Ver</button>
            <button class="btn-download-v" data-id="${v.id}">Download</button>
          </div>
        </div>`
      )
      .join("");

    versaoContainer.querySelectorAll(".btn-ver").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const vid = e.target.dataset.id;
        currentVersaoId = vid;
        apiBlob(`/api/versoes/${vid}/arquivo`)
          .then((blob) => {
            const url = URL.createObjectURL(blob);
            const img = new Image();
            img.onload = () => {
              previewOriginal.src = url;
              showElement("preview-original", true);
              drawImageFit(img);
            };
            img.src = url;
          })
          .catch((err) => alert("Não foi possível carregar a versão: " + err.message));
      });
    });

    versaoContainer.querySelectorAll(".btn-download-v").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        window.open(`/api/versoes/${e.target.dataset.id}/arquivo`, "_blank");
      });
    });

    showElement("versao-container", true);
  }

  // --- POST /api/imagens/{id}/editar ---
  async function aplicarOperacao(opNome, params) {
    if (!currentImagemId) return alert("Nenhuma imagem carregada.");
    clearCanvas("Processando...");
    showElement("preview-original", false);

    try {
      const resp = await fetch(`${API_BASE}/api/imagens/${currentImagemId}/editar`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ operacao: opNome, ...params }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.message || `Erro ${resp.status}`);

      currentVersaoId = data.versaoId;
      await carregarVersoes(currentImagemId);

      apiBlob(`/api/versoes/${data.versaoId}/arquivo`).then((blob) => {
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          previewOriginal.src = url;
          showElement("preview-original", true);
          drawImageFit(img);
        };
        img.src = url;
      });
    } catch (err) {
      console.error(err);
      alert("Erro ao processar operação: " + err.message);
      clearCanvas("Falha na operação.");
    }
  }

  // --- Eventos das operações ---
  document.getElementById("operations").addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    const op = btn.id.replace("btn-", "");

    switch (op) {
      case "remover-fundo": {
        const tolerancia = document.getElementById("tolerancia");
        const corRef = document.getElementById("cor-referencia");
        const p = {};
        if (tolerancia) p.tolerancia = parseInt(tolerancia.value, 10) || 30;
        if (corRef && corRef.value) p.cor_referencia = corRef.value;
        aplicarOperacao("remover_fundo", p);
        break;
      }
      case "escala-cinza":
        aplicarOperacao("escala_cinza", {});
        break;
      case "realcar": {
        const intensidade = document.getElementById("intensidade");
        const brilho = document.getElementById("brilho");
        aplicarOperacao("realcar", {
          intensidade: parseFloat(intensidade.value) || 2,
          brilho: parseFloat(brilho.value) || 1,
        });
        break;
      }
      case "rotacionar": {
        const angulo = document.getElementById("angulo");
        const expand = document.getElementById("expand");
        aplicarOperacao("rotacionar", {
          angulo: parseFloat(angulo.value) || 0,
          expand: expand ? expand.checked : true,
        });
        break;
      }
      case "redimensionar": {
        const largura = document.getElementById("largura");
        const altura = document.getElementById("altura");
        const manter = document.getElementById("manter-proporcao");
        const p = {};
        if (largura) p.largura = parseInt(largura.value, 10) || undefined;
        if (altura) p.altura = parseInt(altura.value, 10) || undefined;
        if (manter) p.manterProporcao = manter.checked;
        aplicarOperacao("redimensionar", p);
        break;
      }
      case "filtro-ia": {
        const estilo = document.getElementById("filtro-ia-estilo");
        aplicarOperacao("filtro_ia", { estilo: estilo ? estilo.value : "pintura" });
        break;
      }
    }
  });

  // --- Botões de ação ---
  btnVersoesHeader.addEventListener("click", () => carregarGaleria());
  btnVersoesMain.addEventListener("click", () => {
    showElement("gallery-container", true);
    carregarGaleria();
  });
  btnDownload.addEventListener("click", () => {
    if (!currentVersaoId) return alert("Nenhuma versão para download.");
    window.open(`/api/versoes/${currentVersaoId}/arquivo`, "_blank");
  });

  // --- Inicialização ---
  fetch(`${API_BASE}/api/health`)
    .then((r) => {
      if (!r.ok) warnBackend();
      else console.log("Backend saudável.");
    })
    .catch(warnBackend);

  function warnBackend() {
    console.warn(
      "Backend não acessível em http://localhost:5000. Inicie o servidor Flask (backend/run.py)."
    );
  }

  // Expor para depuração
  window.editor = { API_BASE, carregarGaleria, carregarVersoes };
})();