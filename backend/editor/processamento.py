"""Processamento de imagens com Pillow (e OpenCV opcional para o filtro_ia).

Todas as operacoes sao deterministicas: a mesma entrada + os mesmos parametros
geram sempre a mesma saida.
"""

from __future__ import annotations

import io
import math
import os
import re
from collections import deque
from dataclasses import dataclass

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from .erros import ErroApi

# ------------------------------------------------------------------ capacidades
PILLOW_VERSAO = getattr(Image, "__version__", None) or "desconhecida"


def _opencv_permitido() -> bool:
    return os.environ.get("EDITOR_SEM_OPENCV", "").strip().lower() not in ("1", "true", "sim", "yes")


OPENCV_DISPONIVEL = False
OPENCV_VERSAO: str | None = None
cv2 = None
np = None
if _opencv_permitido():
    try:  # OpenCV e opcional: sem ele o filtro_ia usa fallback Pillow
        import cv2 as _cv2  # type: ignore
        import numpy as _np  # type: ignore

        cv2 = _cv2
        np = _np
        OPENCV_VERSAO = getattr(_cv2, "__version__", None)
        OPENCV_DISPONIVEL = True
    except Exception:  # pragma: no cover - depende do ambiente
        cv2 = None
        np = None
        OPENCV_DISPONIVEL = False

# ---------------------------------------------------------------------- limites
MAX_LADO = 4096  # lado maximo do resultado de uma edicao
MAX_PIXELS = 16_000_000  # total de pixels do resultado de uma edicao
MAX_PIXELS_FILTRO_PESADO = 4_000_000  # limite para remover_fundo e filtro_ia
MAX_LADO_IMAGEM = 8192  # lado maximo aceito no upload

FORMATOS_ACEITOS: dict[str, tuple[str, str]] = {
    "PNG": ("png", "image/png"),
    "JPEG": ("jpg", "image/jpeg"),
    "WEBP": ("webp", "image/webp"),
    "GIF": ("gif", "image/gif"),
    "BMP": ("bmp", "image/bmp"),
    "TIFF": ("tiff", "image/tiff"),
}

HEX_COR = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass
class Resultado:
    imagem: Image.Image
    simulado: bool
    motor: str
    parametros: dict
    descricao: str


# -------------------------------------------------------------------- validacao
def _validar_chaves(params: dict, permitidas: set[str], operacao: str, campos: dict) -> None:
    for chave in params:
        if chave not in permitidas:
            aceitos = ", ".join(sorted(permitidas)) if permitidas else "nenhum"
            campos[chave] = f'Parametro desconhecido para "{operacao}". Parametros aceitos: {aceitos}.'


def _ler_numero(params: dict, chave: str, padrao, minimo: float, maximo: float, campos: dict, obrigatorio: bool = False):
    if chave not in params or params[chave] is None:
        if obrigatorio:
            campos[chave] = f'"{chave}" e obrigatorio.'
            return None
        return padrao
    valor = params[chave]
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        campos[chave] = f'"{chave}" deve ser um numero.'
        return None
    if valor < minimo or valor > maximo:
        campos[chave] = f'"{chave}" deve estar entre {minimo:g} e {maximo:g}.'
        return None
    return float(valor)


def _ler_inteiro(params: dict, chave: str, padrao, minimo: int, maximo: int, campos: dict, obrigatorio: bool = False):
    if chave not in params or params[chave] is None:
        if obrigatorio:
            campos[chave] = f'"{chave}" e obrigatorio.'
            return None
        return padrao
    valor = params[chave]
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        campos[chave] = f'"{chave}" deve ser um numero inteiro.'
        return None
    if isinstance(valor, float) and not valor.is_integer():
        campos[chave] = f'"{chave}" deve ser um numero inteiro.'
        return None
    inteiro = int(valor)
    if inteiro < minimo or inteiro > maximo:
        campos[chave] = f'"{chave}" deve estar entre {minimo} e {maximo}.'
        return None
    return inteiro


def _ler_booleano(params: dict, chave: str, padrao, campos: dict):
    if chave not in params or params[chave] is None:
        return padrao
    valor = params[chave]
    if not isinstance(valor, bool):
        campos[chave] = f'"{chave}" deve ser true ou false.'
        return padrao
    return valor


def _levantar_se_campos(campos: dict, operacao: str) -> None:
    if campos:
        raise ErroApi(
            422,
            "VALIDACAO",
            f'Parametros invalidos para a operacao "{operacao}".',
            {"campos": campos},
        )


def _erro_imagem_grande(max_pixels: int, operacao: str) -> ErroApi:
    return ErroApi(
        422,
        "IMAGEM_MUITO_GRANDE",
        f'A operacao "{operacao}" aceita imagens de ate {max_pixels:,} pixels. Redimensione a imagem antes.'.replace(",", "."),
        {"maxPixels": max_pixels},
    )


def _validar_tamanho_saida(largura: int, altura: int, operacao: str) -> None:
    if largura > MAX_LADO or altura > MAX_LADO or largura * altura > MAX_PIXELS:
        raise ErroApi(
            422,
            "RESULTADO_MUITO_GRANDE",
            f'O resultado de "{operacao}" ({largura}x{altura}) excede o limite de {MAX_LADO}px por lado e {MAX_PIXELS} pixels.',
            {"largura": largura, "altura": altura, "maxLado": MAX_LADO, "maxPixels": MAX_PIXELS},
        )


def _preservar_alfa(original: Image.Image, trabalho_rgb: Image.Image) -> Image.Image:
    """Reaplica o canal alfa da imagem original (quando houver) sobre um resultado RGB."""
    tem_alfa = original.mode in ("RGBA", "LA", "PA") or (
        original.mode == "P" and "transparency" in original.info
    )
    rgb = trabalho_rgb.convert("RGB")
    if not tem_alfa:
        return rgb
    resultado = rgb.convert("RGBA")
    resultado.putalpha(original.convert("RGBA").getchannel("A"))
    return resultado


# -------------------------------------------------------------------- operacoes
def _op_escala_cinza(img: Image.Image, params: dict) -> Resultado:
    campos: dict = {}
    _validar_chaves(params, set(), "escala_cinza", campos)
    _levantar_se_campos(campos, "escala_cinza")
    if img.mode == "L":
        cinza = img.copy()
    else:
        cinza = img.convert("RGB").convert("L")
    return Resultado(
        imagem=cinza,
        simulado=False,
        motor="pillow",
        parametros={},
        descricao="Conversao para escala de cinza (luminancia ITU-R 601).",
    )


def _op_realcar(img: Image.Image, params: dict) -> Resultado:
    campos: dict = {}
    _validar_chaves(params, {"intensidade", "brilho"}, "realcar", campos)
    intensidade = _ler_numero(params, "intensidade", 2.0, 0.5, 5.0, campos)
    brilho = _ler_numero(params, "brilho", 1.0, 0.5, 2.0, campos)
    _levantar_se_campos(campos, "realcar")

    trabalho = img.convert("RGB")
    trabalho = ImageEnhance.Brightness(trabalho).enhance(brilho)
    trabalho = ImageEnhance.Contrast(trabalho).enhance(1.0 + 0.15 * intensidade)
    trabalho = ImageEnhance.Color(trabalho).enhance(1.0 + 0.12 * intensidade)
    trabalho = trabalho.filter(
        ImageFilter.UnsharpMask(radius=2, percent=int(round(60 * intensidade)), threshold=2)
    )
    trabalho = ImageEnhance.Sharpness(trabalho).enhance(1.0 + 0.5 * intensidade)
    final = _preservar_alfa(img, trabalho)
    return Resultado(
        imagem=final,
        simulado=False,
        motor="pillow",
        parametros={"intensidade": intensidade, "brilho": brilho},
        descricao=(
            f"Realce com brilho {brilho:g}, contraste, cor, nitidez e mascara de desfoque "
            f"(intensidade {intensidade:g})."
        ),
    )


def _op_rotacionar(img: Image.Image, params: dict) -> Resultado:
    campos: dict = {}
    _validar_chaves(params, {"angulo", "expand"}, "rotacionar", campos)
    angulo = _ler_numero(params, "angulo", None, -360.0, 360.0, campos, obrigatorio=True)
    expand = _ler_booleano(params, "expand", True, campos)
    _levantar_se_campos(campos, "rotacionar")

    rgba = img.convert("RGBA")
    rotacionada = rgba.rotate(
        angulo,
        resample=Image.Resampling.BICUBIC,
        expand=expand,
        fillcolor=(0, 0, 0, 0),
    )
    _validar_tamanho_saida(rotacionada.width, rotacionada.height, "rotacionar")
    return Resultado(
        imagem=rotacionada,
        simulado=False,
        motor="pillow",
        parametros={"angulo": angulo, "expand": expand},
        descricao=(
            f"Rotacao de {angulo:g} graus no sentido anti-horario"
            + (" com expansao do canvas e fundo transparente." if expand else " sem expansao do canvas.")
        ),
    )


def _op_redimensionar(img: Image.Image, params: dict) -> Resultado:
    campos: dict = {}
    _validar_chaves(params, {"largura", "altura", "manterProporcao"}, "redimensionar", campos)
    largura = _ler_inteiro(params, "largura", None, 1, MAX_LADO, campos)
    altura = _ler_inteiro(params, "altura", None, 1, MAX_LADO, campos)
    manter = _ler_booleano(params, "manterProporcao", None, campos)

    if largura is None and altura is None and "largura" not in campos and "altura" not in campos:
        campos["largura"] = 'Informe "largura" e/ou "altura".'
    _levantar_se_campos(campos, "redimensionar")

    orig_w, orig_h = img.size
    if manter is None:
        manter = largura is None or altura is None

    if largura is None:
        largura = max(1, int(round(orig_w * altura / orig_h)))
    elif altura is None:
        altura = max(1, int(round(orig_h * largura / orig_w)))
    elif manter:
        fator = min(largura / orig_w, altura / orig_h)
        largura = max(1, int(round(orig_w * fator)))
        altura = max(1, int(round(orig_h * fator)))

    if largura > MAX_LADO or altura > MAX_LADO:
        campo = "altura" if altura > MAX_LADO else "largura"
        raise ErroApi(
            422,
            "VALIDACAO",
            f'O redimensionamento resultaria em {largura}x{altura}, acima do limite de {MAX_LADO}px por lado.',
            {"campos": {campo: f"O lado resultante excede {MAX_LADO}px."}},
        )
    if largura * altura > MAX_PIXELS:
        raise ErroApi(
            422,
            "VALIDACAO",
            f'O redimensionamento resultaria em {largura}x{altura} ({largura * altura} pixels), acima do limite de {MAX_PIXELS} pixels.',
            {"campos": {"largura": "Reduza as dimensoes solicitadas."}},
        )

    base = img.convert("RGBA") if img.mode in ("P", "PA", "LA") else img
    redimensionada = base.resize((largura, altura), Image.Resampling.LANCZOS)
    return Resultado(
        imagem=redimensionada,
        simulado=False,
        motor="pillow",
        parametros={"largura": largura, "altura": altura, "manterProporcao": bool(manter)},
        descricao=f"Redimensionamento de {orig_w}x{orig_h} para {largura}x{altura} (reamostragem Lanczos).",
    )


def _op_remover_fundo(img: Image.Image, params: dict) -> Resultado:
    """Remocao de fundo simulada: flood-fill 4-conectado a partir dos 4 cantos.

    Um pixel conectado a um canto e considerado fundo quando a distancia
    euclidiana RGB ate a cor de referencia (a cor do proprio canto, ou
    ``cor_referencia`` quando informada) e menor ou igual a ``tolerancia``.
    """
    campos: dict = {}
    _validar_chaves(params, {"tolerancia", "cor_referencia"}, "remover_fundo", campos)
    tolerancia = _ler_inteiro(params, "tolerancia", 30, 0, 255, campos)
    cor_referencia = params.get("cor_referencia")
    cor_ref_rgb: tuple[int, int, int] | None = None
    if cor_referencia is not None:
        if not isinstance(cor_referencia, str) or not HEX_COR.match(cor_referencia):
            campos["cor_referencia"] = 'Formato invalido. Use "#rrggbb".'
        else:
            cor_ref_rgb = (int(cor_referencia[1:3], 16), int(cor_referencia[3:5], 16), int(cor_referencia[5:7], 16))
    _levantar_se_campos(campos, "remover_fundo")

    largura, altura = img.size
    if largura * altura > MAX_PIXELS_FILTRO_PESADO:
        raise _erro_imagem_grande(MAX_PIXELS_FILTRO_PESADO, "remover_fundo")

    rgba = img.convert("RGBA")
    px = rgba.load()
    largura, altura = rgba.size
    total_pixels = largura * altura
    mascara = bytearray(total_pixels)
    limite2 = tolerancia * tolerancia
    fila: deque[tuple[int, int]] = deque()
    removidos = 0

    cantos = ((0, 0), (largura - 1, 0), (0, altura - 1), (largura - 1, altura - 1))
    sementes: list[tuple[int, int, tuple[int, int, int]]] = []
    for cx, cy in cantos:
        ref = cor_ref_rgb if cor_ref_rgb is not None else tuple(px[cx, cy][:3])
        sementes.append((cx, cy, ref))

    for sx, sy, ref in sementes:
        r0, g0, b0 = ref
        indice_semente = sy * largura + sx
        if mascara[indice_semente]:
            continue
        pr, pg, pb = px[sx, sy][0], px[sx, sy][1], px[sx, sy][2]
        if (pr - r0) ** 2 + (pg - g0) ** 2 + (pb - b0) ** 2 > limite2:
            continue
        mascara[indice_semente] = 1
        fila.append((sx, sy))
        while fila:
            x, y = fila.popleft()
            r, g, b, _a = px[x, y]
            px[x, y] = (r, g, b, 0)
            removidos += 1
            if x > 0:
                i = y * largura + (x - 1)
                if not mascara[i]:
                    pr, pg, pb = px[x - 1, y][0], px[x - 1, y][1], px[x - 1, y][2]
                    if (pr - r0) ** 2 + (pg - g0) ** 2 + (pb - b0) ** 2 <= limite2:
                        mascara[i] = 1
                        fila.append((x - 1, y))
            if x < largura - 1:
                i = y * largura + (x + 1)
                if not mascara[i]:
                    pr, pg, pb = px[x + 1, y][0], px[x + 1, y][1], px[x + 1, y][2]
                    if (pr - r0) ** 2 + (pg - g0) ** 2 + (pb - b0) ** 2 <= limite2:
                        mascara[i] = 1
                        fila.append((x + 1, y))
            if y > 0:
                i = (y - 1) * largura + x
                if not mascara[i]:
                    pr, pg, pb = px[x, y - 1][0], px[x, y - 1][1], px[x, y - 1][2]
                    if (pr - r0) ** 2 + (pg - g0) ** 2 + (pb - b0) ** 2 <= limite2:
                        mascara[i] = 1
                        fila.append((x, y - 1))
            if y < altura - 1:
                i = (y + 1) * largura + x
                if not mascara[i]:
                    pr, pg, pb = px[x, y + 1][0], px[x, y + 1][1], px[x, y + 1][2]
                    if (pr - r0) ** 2 + (pg - g0) ** 2 + (pb - b0) ** 2 <= limite2:
                        mascara[i] = 1
                        fila.append((x, y + 1))

    percentual = round((removidos / total_pixels) * 100, 2) if total_pixels else 0.0
    referencia = cor_referencia.lower() if isinstance(cor_referencia, str) else "cor de cada canto"
    return Resultado(
        imagem=rgba,
        simulado=True,
        motor="pillow",
        parametros={
            "tolerancia": tolerancia,
            "cor_referencia": cor_referencia.lower() if isinstance(cor_referencia, str) else None,
            "pixelsRemovidos": removidos,
            "percentualRemovido": percentual,
        },
        descricao=(
            "Remocao de fundo simulada (sem modelo de IA): flood-fill a partir dos quatro cantos, "
            f"tolerancia {tolerancia}, referencia: {referencia}. {removidos} de {total_pixels} "
            f"pixels ({percentual}%) ficaram transparentes."
        ),
    )


ESTILOS_IA: dict[str, str] = {
    "pintura": "Estilizacao tipo pintura",
    "cartoon": "Estilizacao tipo cartoon (suaviza regioes mantendo bordas)",
    "suave": "Suavizacao suave das texturas",
}


def _op_filtro_ia(img: Image.Image, params: dict) -> Resultado:
    campos: dict = {}
    _validar_chaves(params, {"estilo"}, "filtro_ia", campos)
    estilo = params.get("estilo", "pintura")
    if estilo is None:
        estilo = "pintura"
    if not isinstance(estilo, str) or estilo not in ESTILOS_IA:
        campos["estilo"] = f'"estilo" deve ser um de: {", ".join(ESTILOS_IA)}.'
    _levantar_se_campos(campos, "filtro_ia")

    largura, altura = img.size
    if largura * altura > MAX_PIXELS_FILTRO_PESADO:
        raise _erro_imagem_grande(MAX_PIXELS_FILTRO_PESADO, "filtro_ia")

    if OPENCV_DISPONIVEL and cv2 is not None and np is not None:
        rgb = img.convert("RGB")
        bgr = np.ascontiguousarray(np.asarray(rgb)[:, :, ::-1])
        if estilo == "pintura":
            saida = cv2.stylization(bgr, sigma_s=60, sigma_r=0.45)
        elif estilo == "cartoon":
            saida = cv2.edgePreservingFilter(bgr, flags=cv2.RECURS_FILTER, sigma_s=60, sigma_r=0.4)
        else:
            saida = cv2.bilateralFilter(bgr, 9, 75, 75)
        trabalho = Image.fromarray(np.ascontiguousarray(saida[:, :, ::-1]), "RGB")
        final = _preservar_alfa(img, trabalho)
        return Resultado(
            imagem=final,
            simulado=False,
            motor="opencv",
            parametros={"estilo": estilo},
            descricao=(
                f"Filtro de estilizacao '{estilo}' ({ESTILOS_IA[estilo].lower()}) via OpenCV "
                f"{OPENCV_VERSAO}. E um filtro classico deterministico, nao um modelo de IA generativa."
            ),
        )

    # Fallback sem OpenCV: aproximacao com filtros do Pillow (marcada como simulada)
    base = img.convert("RGB")
    if estilo == "pintura":
        trabalho = base.filter(ImageFilter.SMOOTH_MORE)
        trabalho = ImageEnhance.Color(trabalho).enhance(1.35)
        trabalho = ImageEnhance.Contrast(trabalho).enhance(1.1)
    elif estilo == "cartoon":
        trabalho = base.filter(ImageFilter.SMOOTH_MORE).filter(ImageFilter.SMOOTH_MORE)
        trabalho = ImageOps.posterize(trabalho, 4)
        trabalho = ImageEnhance.Contrast(trabalho).enhance(1.15)
    else:
        trabalho = base.filter(ImageFilter.GaussianBlur(2))
        trabalho = ImageEnhance.Brightness(trabalho).enhance(1.03)
        trabalho = ImageEnhance.Color(trabalho).enhance(1.05)
    final = _preservar_alfa(img, trabalho)
    return Resultado(
        imagem=final,
        simulado=True,
        motor="pillow",
        parametros={"estilo": estilo},
        descricao=(
            f"Filtro de estilizacao '{estilo}' simulado com Pillow (OpenCV indisponivel): "
            f"{ESTILOS_IA[estilo].lower()}."
        ),
    )


OPERACOES = {
    "remover_fundo": _op_remover_fundo,
    "escala_cinza": _op_escala_cinza,
    "realcar": _op_realcar,
    "rotacionar": _op_rotacionar,
    "redimensionar": _op_redimensionar,
    "filtro_ia": _op_filtro_ia,
}

OPERACOES_SIMULADAS = {"remover_fundo"}


def operacoes_disponiveis() -> list[str]:
    return list(OPERACOES.keys())


def processar(img: Image.Image, operacao: str, parametros: dict) -> Resultado:
    """Aplica a operacao a imagem e devolve o Resultado (novo objeto; nao altera ``img``)."""
    funcao = OPERACOES[operacao]
    return funcao(img, dict(parametros))


# ----------------------------------------------------------------------- upload
def inspecionar_imagem(dados: bytes) -> dict:
    """Valida os bytes de uma imagem enviada e retorna formato/dimensoes/extensao/mime."""
    if not dados:
        raise ErroApi(400, "ARQUIVO_VAZIO", "O arquivo de imagem esta vazio.")
    try:
        with Image.open(io.BytesIO(dados)) as img:
            formato = (img.format or "").upper()
            largura, altura = img.size
            # forca a decodificacao para detectar arquivos truncados/corrompidos
            img.load()
    except Image.DecompressionBombError:
        raise ErroApi(422, "IMAGEM_MUITO_GRANDE", "A imagem excede o limite de pixels permitido.")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError):
        raise ErroApi(
            422,
            "IMAGEM_INVALIDA",
            "O arquivo enviado nao e uma imagem valida ou esta corrompido.",
        )

    if formato not in FORMATOS_ACEITOS:
        raise ErroApi(
            415,
            "FORMATO_NAO_SUPORTADO",
            f"Formato de imagem \"{formato or 'desconhecido'}\" nao suportado. Formatos aceitos: {', '.join(FORMATOS_ACEITOS)}.",
            {"formatosAceitos": list(FORMATOS_ACEITOS.keys())},
        )
    if largura <= 0 or altura <= 0:
        raise ErroApi(422, "IMAGEM_INVALIDA", "A imagem possui dimensoes invalidas.")
    if largura > MAX_LADO_IMAGEM or altura > MAX_LADO_IMAGEM:
        raise ErroApi(
            422,
            "IMAGEM_MUITO_GRANDE",
            f"A imagem ({largura}x{altura}) excede o limite de {MAX_LADO_IMAGEM}px por lado.",
            {"largura": largura, "altura": altura, "maxLado": MAX_LADO_IMAGEM},
        )
    if largura * altura > MAX_PIXELS:
        raise ErroApi(
            422,
            "IMAGEM_MUITO_GRANDE",
            f"A imagem ({largura}x{altura}) excede o limite de {MAX_PIXELS} pixels.",
            {"largura": largura, "altura": altura, "maxPixels": MAX_PIXELS},
        )

    extensao, mime = FORMATOS_ACEITOS[formato]
    return {
        "formato": formato,
        "largura": largura,
        "altura": altura,
        "extensao": extensao,
        "mimeType": mime,
    }
