
import os
import json
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
import html
import re
import time
import unicodedata
import hashlib
from pathlib import Path

# ==========================================
# METEOPLACITA 4.0 - TARJETAS GRAFICAS
# ==========================================

TOKEN = os.environ["DISCORD_TOKEN"]
CHANNEL_ID = os.environ["DISCORD_CHANNEL_ID"]

RSS_URL = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAE_wah_RSS.xml"

DISCORD_URL = f"https://discord.com/api/v10/channels/{CHANNEL_ID}/messages"

IMAGENES_URL = "https://raw.githubusercontent.com/mohalaoutt79/MeteoPlacita/main/imagenes/"

MAX_AVISOS = 5
HISTORIAL = Path("avisos_publicados.json")
ROTACION = Path("rotacion_imagenes.json")

# ==========================================
# SISTEMA ANTIDUPLICADOS
# ==========================================

if HISTORIAL.exists():
    publicados = set(
        json.loads(HISTORIAL.read_text(encoding="utf-8"))
    )
else:
    publicados = set()


def identificar_aviso(aviso):
    contenido = aviso["titulo"] + "|" + aviso["descripcion"]

    return hashlib.sha256(
        contenido.encode("utf-8")
    ).hexdigest()


def guardar_historial():
    temporal = HISTORIAL.with_suffix(".tmp")

    temporal.write_text(
        json.dumps(sorted(publicados), indent=2),
        encoding="utf-8"
    )

    temporal.replace(HISTORIAL)


# ==========================================
# DETECTAR FENOMENO METEOROLOGICO
# ==========================================

def normalizar(texto):
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto.lower())
        if unicodedata.category(caracter) != "Mn"
    )


def detectar_fenomeno(titulo):

    texto = normalizar(titulo.split(".")[0])

    fenomenos = [
        (
            ["costeros", "costero", "oleaje"],
            "🌊 Fenómenos costeros",
            "costeros.jpg"
        ),
        (
            ["tormenta"],
            "⛈️ Tormentas",
            "tormentas.jpg"
        ),
        (
            ["lluvia", "precipitacion"],
            "🌧️ Lluvias intensas",
            "lluvias.jpg"
        ),
        (
            ["nieve", "nevada"],
            "❄️ Nevadas",
            "nevada.jpg"
        ),
        (
            ["viento"],
            "💨 Fuertes vientos",
            "viento.jpg"
        ),
        (
            ["temperaturas maximas", "calor"],
            "🌡️ Temperaturas máximas",
            "calor.jpg"
        ),
        (
            ["temperaturas minimas", "frio", "helada"],
            "🥶 Temperaturas mínimas",
            "frio.jpg"
        )
    ]

    for palabras, nombre, imagen in fenomenos:
        if any(palabra in texto for palabra in palabras):
            return nombre, imagen

    return "🌦️ Aviso meteorológico", None


def cargar_rotacion():
    if not ROTACION.exists():
        return {}
    try:
        return json.loads(ROTACION.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        print("Aviso: no se pudo leer la rotación; se inicia desde la primera imagen.")
        return {}


rotacion = cargar_rotacion()


def seleccionar_imagen(imagen_base):
    """
    Recorre las imágenes de cada fenómeno en orden, sin repetir la última
    hasta haber pasado por las demás. El avance se guarda tras publicar.
    """
    if not imagen_base:
        return None

    carpeta = Path("imagenes")
    ruta_base = Path(imagen_base)
    extensiones = {".jpg", ".jpeg", ".png", ".webp"}

    candidatas = sorted(
        ruta for ruta in carpeta.glob(ruta_base.stem + "*")
        if ruta.is_file() and ruta.suffix.lower() in extensiones
    )

    if not candidatas:
        return None

    nombres = [ruta.name for ruta in candidatas]
    ultima = rotacion.get(ruta_base.stem)

    if ultima in nombres:
        indice = (nombres.index(ultima) + 1) % len(nombres)
    else:
        indice = 0

    return nombres[indice]


def guardar_rotacion(imagen_base, imagen_elegida):
    if not imagen_base or not imagen_elegida:
        return

    rotacion[Path(imagen_base).stem] = imagen_elegida
    temporal = ROTACION.with_suffix(".tmp")
    temporal.write_text(
        json.dumps(rotacion, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temporal.replace(ROTACION)


# ==========================================
# EXTRAER FECHAS
# ==========================================

def extraer_fechas(descripcion):

    patron = (
        r"(\d{1,2}:\d{2})\s+"
        r"(\d{2}-\d{2}-\d{4})\s*"
        r"(CEST|CET)?"
    )

    fechas = re.findall(
        patron,
        descripcion,
        flags=re.IGNORECASE
    )

    def formatear(fecha):
        hora, dia, zona = fecha
        dia = dia.replace("-", "/")
        return f"{dia} · {hora} {zona}".strip()

    if len(fechas) >= 2:
        return formatear(fechas[0]), formatear(fechas[1])

    return None, None


# ==========================================
# CONSULTAR AEMET
# ==========================================

solicitud = urllib.request.Request(
    RSS_URL,
    headers={"User-Agent": "MeteoPlacita/3.0"}
)

with urllib.request.urlopen(solicitud, timeout=30) as respuesta:
    datos = respuesta.read()

raiz = ET.fromstring(datos)
avisos = []

# ==========================================
# CLASIFICAR AVISOS
# ==========================================

for item in raiz.findall(".//item"):

    titulo = item.findtext("title", "")
    descripcion = item.findtext("description", "")
    enlace = item.findtext("link", "")

    descripcion = html.unescape(descripcion)
    descripcion = re.sub(r"<[^>]+>", "", descripcion)

    if "nivel rojo" in titulo.lower():
        color = 0xED4245
        emoji = "🔴"
        nivel = "ROJO"
        peligro = "Extraordinario"
        prioridad = 3

    elif "nivel naranja" in titulo.lower():
        color = 0xE67E22
        emoji = "🟠"
        nivel = "NARANJA"
        peligro = "Importante"
        prioridad = 2

    elif "nivel amarillo" in titulo.lower():
        color = 0xF1C40F
        emoji = "🟡"
        nivel = "AMARILLO"
        peligro = "Bajo"
        prioridad = 1

    else:
        continue

    titulo_limpio = re.sub(
        r"^Aviso\.\s*Nivel\s+(rojo|naranja|amarillo)\.\s*",
        "",
        titulo,
        flags=re.IGNORECASE
    ).strip()

    fenomeno, imagen = detectar_fenomeno(titulo_limpio)

    partes = titulo_limpio.split(".", 1)

    zona = (
        partes[1].strip().rstrip(".")
        if len(partes) > 1
        else "Consultar aviso oficial"
    )

    inicio, fin = extraer_fechas(descripcion)

    avisos.append({
        "titulo": titulo,
        "titulo_limpio": titulo_limpio,
        "descripcion": descripcion,
        "enlace": enlace,
        "color": color,
        "emoji": emoji,
        "nivel": nivel,
        "peligro": peligro,
        "prioridad": prioridad,
        "fenomeno": fenomeno,
        "imagen": imagen,
        "zona": zona,
        "inicio": inicio,
        "fin": fin
    })


# ==========================================
# ORDENAR POR NIVEL DE PELIGRO
# ==========================================

avisos.sort(
    key=lambda aviso: aviso["prioridad"],
    reverse=True
)

print("Avisos encontrados:", len(avisos))
print("Avisos registrados:", len(publicados))

# INICIALIZACION DEL HISTORIAL

if os.environ.get("INICIALIZAR_HISTORIAL") == "true":
    for aviso in avisos:
        publicados.add(identificar_aviso(aviso))

    guardar_historial()

    print("Historial inicializado correctamente.")
    print("Total de avisos registrados:", len(publicados))
    print("No se han enviado mensajes a Discord.")
    raise SystemExit(0)

contador = 0
repetidos = 0



# ==========================================
# GENERAR TARJETA GRAFICA
# ==========================================

def generar_tarjeta(aviso, imagen_elegida, destino="meteo_placita.png"):
    """Crea una tarjeta meteorológica lista para adjuntar en Discord."""
    from PIL import Image, ImageDraw, ImageFont
    import textwrap

    ancho, alto = 1200, 675
    ruta_imagen = Path("imagenes") / imagen_elegida if imagen_elegida else None

    if ruta_imagen and ruta_imagen.is_file():
        fondo = Image.open(ruta_imagen).convert("RGB")
        escala = max(ancho / fondo.width, alto / fondo.height)
        nuevo = fondo.resize(
            (int(fondo.width * escala), int(fondo.height * escala)),
            Image.Resampling.LANCZOS
        )
        izquierda = (nuevo.width - ancho) // 2
        arriba = (nuevo.height - alto) // 2
        tarjeta = nuevo.crop((izquierda, arriba, izquierda + ancho, arriba + alto)).convert("RGBA")
    else:
        tarjeta = Image.new("RGBA", (ancho, alto), (25, 38, 52, 255))

    # Oscurecer la fotografía para que el texto siempre sea legible.
    capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    pixeles = capa.load()
    for y in range(alto):
        alpha = int(35 + 155 * (y / alto) ** 1.7)
        for x in range(ancho):
            extra = int(45 * (1 - x / ancho))
            pixeles[x, y] = (5, 12, 22, min(220, alpha + extra))
    tarjeta = Image.alpha_composite(tarjeta, capa)
    dibujo = ImageDraw.Draw(tarjeta)

    def cargar_fuente(tamano, negrita=False):
        candidatos = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if negrita
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if negrita
            else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
        ]
        for archivo in candidatos:
            if Path(archivo).exists():
                return ImageFont.truetype(archivo, tamano)
        return ImageFont.load_default()

    fuente_marca = cargar_fuente(23, True)
    fuente_titulo = cargar_fuente(58, True)
    fuente_zona = cargar_fuente(27)
    fuente_etiqueta = cargar_fuente(17, True)
    fuente_valor = cargar_fuente(27, True)
    fuente_fecha = cargar_fuente(22, True)
    fuente_pie = cargar_fuente(16)

    # Identidad visual.
    color_acento = (aviso["color"] >> 16 & 255, aviso["color"] >> 8 & 255, aviso["color"] & 255)
    dibujo.rounded_rectangle((76, 62, 86, 116), radius=5, fill=color_acento + (255,))
    dibujo.text((108, 68), "PROYECTO PLACITA 2.0", font=fuente_marca, fill=(255, 255, 255, 245))

    titulo = re.sub(r"^[^\w]+", "", aviso["fenomeno"]).strip().upper()
    if len(titulo) > 25:
        fuente_titulo = cargar_fuente(48, True)
    dibujo.rounded_rectangle((76, 160, 88, 265), radius=6, fill=color_acento + (255,))
    dibujo.text((112, 165), titulo, font=fuente_titulo, fill=(255, 255, 255, 255))

    zona = aviso["zona"].strip()
    if len(zona) > 65:
        zona = zona[:62].rsplit(" ", 1)[0] + "..."
    dibujo.text((112, 245), zona, font=fuente_zona, fill=(238, 243, 248, 255))

    # Panel inferior con la vigencia y el nivel del aviso.
    panel = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    panel_dibujo = ImageDraw.Draw(panel)
    panel_dibujo.rounded_rectangle(
        (76, 365, 1124, 585),
        radius=22,
        fill=(10, 19, 31, 224),
        outline=(255, 255, 255, 35),
        width=2
    )
    tarjeta = Image.alpha_composite(tarjeta, panel)
    dibujo = ImageDraw.Draw(tarjeta)

    dibujo.text((112, 397), "INICIO", font=fuente_etiqueta, fill=(177, 190, 204, 255))
    dibujo.text((112, 432), aviso["inicio"] or "Consultar AEMET", font=fuente_fecha, fill=(255, 255, 255, 255))

    dibujo.text((510, 397), "FIN", font=fuente_etiqueta, fill=(177, 190, 204, 255))
    dibujo.text((510, 432), aviso["fin"] or "Consultar AEMET", font=fuente_fecha, fill=(255, 255, 255, 255))

    dibujo.text((930, 397), "NIVEL DE AVISO", font=fuente_etiqueta, fill=(177, 190, 204, 255))
    dibujo.text((930, 432), aviso["nivel"], font=cargar_fuente(31, True), fill=color_acento + (255,))

    dibujo.text(
        (112, 525),
        "FUENTE: AEMET  ·  AVISOS OFICIALES",
        font=fuente_pie,
        fill=(205, 215, 225, 255)
    )
    dibujo.text(
        (930, 525),
        "LA PLACITA",
        font=fuente_pie,
        fill=(205, 215, 225, 255)
    )

    tarjeta.convert("RGB").save(destino, format="PNG", optimize=True)
    return Path(destino)


def crear_peticion_discord(tarjeta, enlace_oficial, color):
    """Prepara el envío multipart para adjuntar la tarjeta como imagen del embed."""
    boundary = "----MeteoPlacitaBoundary7MA4YWxkTrZu0gW"
    with open(tarjeta, "rb") as archivo:
        imagen = archivo.read()

    embed = {
        "color": color,
        "image": {"url": "attachment://meteo_placita.png"},
        "url": enlace_oficial
    }
    mensaje = {
        "embeds": [embed],
        "allowed_mentions": {"parse": []}
    }

    partes = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="payload_json"\r\n',
        b"Content-Type: application/json\r\n\r\n",
        json.dumps(mensaje, ensure_ascii=False).encode("utf-8"),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="files[0]"; filename="meteo_placita.png"\r\n',
        b"Content-Type: image/png\r\n\r\n",
        imagen,
        b"\r\n",
        f"--{boundary}--\r\n".encode()
    ]

    return urllib.request.Request(
        DISCORD_URL,
        data=b"".join(partes),
        headers={
            "Authorization": f"Bot {TOKEN}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "MeteoPlacita/4.0"
        },
        method="POST"
    )

# ==========================================
# PUBLICAR EN DISCORD
# ==========================================

for aviso in avisos:

    if contador >= MAX_AVISOS:
        print("Limite de publicaciones alcanzado.")
        break

    identificador = identificar_aviso(aviso)

    if identificador in publicados:
        repetidos += 1
        print("Aviso repetido:", aviso["titulo"])
        continue

    imagen_elegida = seleccionar_imagen(aviso["imagen"])

    enlace_oficial = (
        aviso["enlace"]
        if aviso["enlace"].startswith("https://")
        else "https://www.aemet.es"
    )

    tarjeta = generar_tarjeta(aviso, imagen_elegida)
    peticion = crear_peticion_discord(
        tarjeta,
        enlace_oficial,
        aviso["color"]
    )

    try:
        with urllib.request.urlopen(peticion, timeout=30) as respuesta:
            print("Publicado como tarjeta gráfica:", aviso["titulo"])
            print("Estado HTTP:", respuesta.status)

            publicados.add(identificador)
            guardar_historial()
            guardar_rotacion(aviso["imagen"], imagen_elegida)
            contador += 1

    except urllib.error.HTTPError as error:
        print("Error HTTP:", error.code)
        print(error.read().decode("utf-8"))
        raise
    finally:
        if tarjeta.exists():
            tarjeta.unlink()

    time.sleep(2)

# ==========================================
# RESUMEN DE LA EJECUCION
# ==========================================

print("-----------------------------------")
print("METEOPLACITA 4.0 - TARJETAS GRAFICAS")
print("Avisos encontrados:", len(avisos))
print("Nuevos avisos publicados:", contador)
print("Avisos repetidos omitidos:", repetidos)
print("Total de avisos registrados:", len(publicados))
print("Ejecucion finalizada correctamente.")
