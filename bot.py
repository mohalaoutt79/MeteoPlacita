import os
import json
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
import html
import re
import time

# CONFIGURACION

TOKEN = os.environ["DISCORD_TOKEN"]
CHANNEL_ID = os.environ["DISCORD_CHANNEL_ID"]

RSS_URL = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAE_wah_RSS.xml"

DISCORD_URL = f"https://discord.com/api/v10/channels/{CHANNEL_ID}/messages"

MAX_AVISOS = 3

# OBTENER AVISOS DE AEMET

solicitud = urllib.request.Request(
    RSS_URL,
    headers={"User-Agent": "MeteoPlacita/1.0"}
)

with urllib.request.urlopen(solicitud, timeout=30) as respuesta:
    datos = respuesta.read()

raiz = ET.fromstring(datos)
avisos = []

# CLASIFICAR LOS AVISOS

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

    avisos.append({
        "titulo": titulo,
        "descripcion": descripcion,
        "enlace": enlace,
        "color": color,
        "emoji": emoji,
        "nivel": nivel,
        "peligro": peligro,
        "prioridad": prioridad
    })

# ORDENAR POR NIVEL DE PELIGRO

avisos.sort(
    key=lambda aviso: aviso["prioridad"],
    reverse=True
)

print("Avisos encontrados:", len(avisos))

# PUBLICAR EN DISCORD

for aviso in avisos[:MAX_AVISOS]:

    titulo_limpio = re.sub(
        r"^Aviso\.\s*Nivel\s+(rojo|naranja|amarillo)\.\s*",
        "",
        aviso["titulo"],
        flags=re.IGNORECASE
    )

    embed = {
        "author": {
            "name": "🇪🇸 AEMET | METEOALERTA",
            "url": "https://www.aemet.es"
        },
        "title": f'{aviso["emoji"]} AVISO {aviso["nivel"]}',
        "description": (
            f'## {titulo_limpio}\n'
            f'**📋 Información del aviso**\n'
            f'{aviso["descripcion"][:3000]}'
        ),
        "color": aviso["color"],
        "fields": [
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
        ],
        "footer": {
            "text": "🌦️ MeteoPlacita • Proyecto Placita 2.0"
        }
    }

    mensaje = {
        "embeds": [embed],
        "allowed_mentions": {
            "parse": []
        }
    }

    peticion = urllib.request.Request(
        DISCORD_URL,
        data=json.dumps(mensaje).encode("utf-8"),
        headers={
            "Authorization": f"Bot {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "MeteoPlacita/1.0"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(
            peticion, timeout=30
        ) as respuesta:
            print("Publicado:", aviso["titulo"])
            print("Estado HTTP:", respuesta.status)

    except urllib.error.HTTPError as error:
        print("Error HTTP:", error.code)
        print(error.read().decode("utf-8"))
        raise

    time.sleep(2)

print("Ejecucion finalizada correctamente.")
