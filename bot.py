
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
# METEOPLACITA 3.0 - CONFIGURACION
# ==========================================

TOKEN = os.environ["DISCORD_TOKEN"]
CHANNEL_ID = os.environ["DISCORD_CHANNEL_ID"]

RSS_URL = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAE_wah_RSS.xml"

DISCORD_URL = f"https://discord.com/api/v10/channels/{CHANNEL_ID}/messages"

IMAGENES_URL = "https://raw.githubusercontent.com/mohalaoutt79/MeteoPlacita/main/imagenes/"

MAX_AVISOS = 5
HISTORIAL = Path("avisos_publicados.json")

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

    campos = []

    if aviso["inicio"] and aviso["fin"]:

        campos.extend([
            {
                "name": "📅 Inicio del aviso",
                "value": aviso["inicio"],
                "inline": True
            },
            {
                "name": "📅 Fin del aviso",
                "value": aviso["fin"],
                "inline": True
            }
        ])

    campos.extend([
        {
            "name": "⚠️ Nivel de peligro",
            "value": aviso["peligro"],
            "inline": True
        },
        {
            "name": "📡 Fuente oficial",
            "value": "AEMET",
            "inline": True
        },
        {
            "name": "🔗 Más información",
            "value": (
                "[Consultar aviso oficial]"
                f'({aviso["enlace"]})'
                if aviso["enlace"].startswith("https://")
                else "[Consultar AEMET](https://www.aemet.es)"
            ),
            "inline": False
        }
    ])

    descripcion_embed = (
        f'## {aviso["fenomeno"]}\n'
        f'**📍 Zona afectada**\n'
        f'{aviso["zona"]}\n\n'
        f'**📋 Información oficial**\n'
        f'{aviso["descripcion"][:3000]}'
    )

    embed = {
        "author": {
            "name": "🇪🇸 AEMET | METEOALERTA",
            "url": "https://www.aemet.es"
        },
        "title": f'{aviso["emoji"]} AVISO {aviso["nivel"]}',
        "description": descripcion_embed,
        "color": aviso["color"],
        "fields": campos,
        "footer": {
            "text": "🌦️ MeteoPlacita • Proyecto Placita 2.0"
        }
    }

    if aviso["imagen"]:

        embed["image"] = {
            "url": IMAGENES_URL + aviso["imagen"]
        }

        embed["footer"]["text"] += " • Imagen ilustrativa"

    mensaje = {
        "embeds": [embed],
        "allowed_mentions": {
            "parse": []
        }
    }

    peticion = urllib.request.Request(
        DISCORD_URL,
        data=json.dumps(
            mensaje,
            ensure_ascii=False
        ).encode("utf-8"),
        headers={
            "Authorization": f"Bot {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "MeteoPlacita/3.0"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(
            peticion, timeout=30
        ) as respuesta:
            print("Publicado:", aviso["titulo"])
            print("Estado HTTP:", respuesta.status)

            publicados.add(identificador)
            guardar_historial()
            contador += 1

    except urllib.error.HTTPError as error:
        print("Error HTTP:", error.code)
        print(error.read().decode("utf-8"))
        raise

    time.sleep(2)

# ==========================================
# RESUMEN DE LA EJECUCION
# ==========================================

print("-----------------------------------")
print("METEOPLACITA 3.0")
print("Avisos encontrados:", len(avisos))
print("Nuevos avisos publicados:", contador)
print("Avisos repetidos omitidos:", repetidos)
print("Total de avisos registrados:", len(publicados))
print("Ejecucion finalizada correctamente.")
