import urllib.request
import xml.etree.ElementTree as ET

RSS_URL = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAE_wah_RSS.xml"

solicitud = urllib.request.Request(
    RSS_URL,
    headers={"User-Agent": "MeteoPlacita/1.0"}
)

with urllib.request.urlopen(solicitud, timeout=30) as respuesta:
    datos = respuesta.read()

raiz = ET.fromstring(datos)
avisos = []

for item in raiz.findall(".//item"):
    titulo = item.findtext("title", "")
    descripcion = item.findtext("description", "")
    enlace = item.findtext("link", "")

    if "nivel rojo" in titulo.lower():
        color = 0xED4245
        emoji = "🔴"
    elif "nivel naranja" in titulo.lower():
        color = 0xE67E22
        emoji = "🟠"
    elif "nivel amarillo" in titulo.lower():
        color = 0xF1C40F
        emoji = "🟡"
    else:
        continue

    avisos.append({
        "titulo": titulo,
        "descripcion": descripcion,
        "enlace": enlace,
        "color": color,
        "emoji": emoji
    })

print("Avisos encontrados:", len(avisos))

for aviso in avisos:
    print(aviso["titulo"])



import os
import json
import urllib.request

TOKEN = os.environ["DISCORD_TOKEN"]
CHANNEL_ID = os.environ["DISCORD_CHANNEL_ID"]

url = f"https://discord.com/api/v10/channels/{CHANNEL_ID}/messages"

mensaje = {
    "embeds": [
        {
            "title": "🌦️ MeteoPlacita",
            "description": (
                "🇪🇸 Servicio meteorológico de La Placita.\n\n"
                "La conexión con Discord funciona correctamente."
            ),
            "color": 3447003,
            "footer": {
                "text": "MeteoPlacita | Proyecto Placita 2.0"
            }
        }
    ]
}

peticion = urllib.request.Request(
    url,
    data=json.dumps(mensaje).encode("utf-8"),
    headers={
        "Authorization": f"Bot {TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": "MeteoPlacita/1.0"
    },
    method="POST"
)

import urllib.error

try:
    with urllib.request.urlopen(peticion) as respuesta:
        print("Mensaje enviado:", respuesta.status)
except urllib.error.HTTPError as error:
    print("Codigo HTTP:", error.code)
    print("Respuesta:", error.read().decode("utf-8"))
    raise
