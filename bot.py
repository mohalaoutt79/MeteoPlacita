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
