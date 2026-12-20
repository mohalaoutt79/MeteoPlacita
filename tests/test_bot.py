
import ast
import json
import os
import tempfile
import unittest
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "bot.py"
IMAGE_DIR = ROOT / "imagenes"

EXPECTED = {
    "calor": "calor.jpg",
    "costeros": "costeros.jpg",
    "frio": "frio.jpg",
    "lluvias": "lluvias.jpg",
    "nevada": "nevada.jpg",
    "tormentas": "tormentas.jpg",
    "viento": "viento.jpg",
}


def load_rotation_functions():
    """Carga las funciones puras sin ejecutar llamadas a AEMET o Discord."""
    tree = ast.parse(BOT.read_text(encoding="utf-8"))

    wanted = {
        "normalizar",
        "detectar_fenomeno",
        "seleccionar_imagen",
        "guardar_rotacion",
    }

    nodes = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name in wanted
    ]

    namespace = {
        "unicodedata": unicodedata,
        "json": json,
        "Path": Path,
        "ROTACION": Path("rotacion_imagenes.json"),
        "rotacion": {},
    }

    exec(
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            str(BOT),
            "exec"
        ),
        namespace
    )

    return namespace


class MeteoPlacitaTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.bot = load_rotation_functions()

    def test_bot_has_valid_python_syntax(self):
        ast.parse(BOT.read_text(encoding="utf-8"))

    def test_all_seven_image_families_have_five_images(self):
        for base in EXPECTED.values():
            with self.subTest(fenomeno=base):
                files = sorted(
                    IMAGE_DIR.glob(Path(base).stem + "*")
                )

                files = [
                    p for p in files
                    if p.is_file()
                    and p.suffix.lower() in {
                        ".jpg", ".jpeg", ".png", ".webp"
                    }
                ]

                self.assertGreaterEqual(
                    len(files),
                    5,
                    f"Faltan imágenes para {base}: "
                    f"{len(files)} encontradas"
                )

                self.assertTrue(
                    (IMAGE_DIR / base).is_file(),
                    f"No existe la imagen base {base}"
                )

    def test_each_weather_phenomenon_is_detected(self):
        detect = self.bot["detectar_fenomeno"]

        cases = {
            "Temperaturas máximas": "calor.jpg",
            "Fenómenos costeros": "costeros.jpg",
            "Temperaturas mínimas y frío": "frio.jpg",
            "Lluvia y precipitación": "lluvias.jpg",
            "Nevada y nieve": "nevada.jpg",
            "Tormenta": "tormentas.jpg",
            "Viento": "viento.jpg",
        }

        for title, expected_image in cases.items():
            with self.subTest(titulo=title):
                _, image = detect(title)
                self.assertEqual(image, expected_image)

    def test_rotation_advances_and_returns_to_first_image_after_cycle(self):
        with tempfile.TemporaryDirectory() as temp:
            old_cwd = Path.cwd()
            os.chdir(temp)

            try:
                image_dir = Path("imagenes")
                image_dir.mkdir()

                for name in (
                    "lluvias.jpg",
                    "lluvias_02.jpg",
                    "lluvias_03.jpg",
                ):
                    (image_dir / name).write_bytes(b"test")

                self.bot["ROTACION"] = Path(
                    "rotacion_imagenes.json"
                )
                self.bot["rotacion"] = {}

                select = self.bot["seleccionar_imagen"]
                save = self.bot["guardar_rotacion"]

                chosen = [select("lluvias.jpg")]

                for _ in range(2):
                    save("lluvias.jpg", chosen[-1])
                    chosen.append(select("lluvias.jpg"))

                save("lluvias.jpg", chosen[-1])
                chosen.append(select("lluvias.jpg"))

                self.assertEqual(
                    chosen,
                    [
                        "lluvias.jpg",
                        "lluvias_02.jpg",
                        "lluvias_03.jpg",
                        "lluvias.jpg",
                    ]
                )

            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
