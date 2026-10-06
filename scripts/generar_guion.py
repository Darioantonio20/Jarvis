"""
Fase 1a – Imágenes → guion.json
Usa la API de Claude para leer cada imagen y escribir un texto didáctico
en español de México para narración en voz.

Uso:
    python scripts/generar_guion.py <nombre_curso> "<prompt_contexto>"

Ejemplo:
    python scripts/generar_guion.py intro_excel "Curso básico de Excel para adultos"
"""

import sys
import json
import base64
import os
from pathlib import Path

from dotenv import load_dotenv
import anthropic

load_dotenv()

VOICE_WORDS_PER_MINUTE = 130   # ritmo de Dalia (ajustable)
MAX_WORDS_PER_SLIDE = 60       # ~27 segundos máximo por slide


def imagen_a_base64(ruta: Path) -> tuple[str, str]:
    """Devuelve (base64_data, media_type) para una imagen."""
    ext = ruta.suffix.lower()
    media_types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    media_type = media_types.get(ext, "image/png")
    data = base64.standard_b64encode(ruta.read_bytes()).decode("utf-8")
    return data, media_type


def generar_guion(nombre_curso: str, prompt_contexto: str) -> None:
    carpeta_imagenes = Path("cursos") / nombre_curso / "imagenes"
    if not carpeta_imagenes.exists():
        print(f"ERROR: No existe la carpeta {carpeta_imagenes}")
        sys.exit(1)

    imagenes = sorted(carpeta_imagenes.glob("*.png")) + \
               sorted(carpeta_imagenes.glob("*.jpg")) + \
               sorted(carpeta_imagenes.glob("*.jpeg"))
    imagenes = sorted(imagenes, key=lambda p: p.name)

    if not imagenes:
        print(f"ERROR: No hay imágenes en {carpeta_imagenes}")
        sys.exit(1)

    print(f"Encontré {len(imagenes)} imagen(es) en '{nombre_curso}'")

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    slides = []
    for i, img_path in enumerate(imagenes, start=1):
        print(f"  Analizando {img_path.name} ({i}/{len(imagenes)})...")

        b64, media_type = imagen_a_base64(img_path)

        system_prompt = (
            "Eres un guionista didáctico experto en cursos de formación para adultos "
            "en México. Escribes narración clara, amigable y en español neutro de México. "
            "Cada texto debe ser continuo, sin viñetas, listo para leer en voz alta. "
            f"Contexto del curso: {prompt_contexto}."
        )

        user_prompt = (
            f"Esta es la diapositiva {i} de {len(imagenes)}. "
            f"Escribe un párrafo de narración en voz (máximo {MAX_WORDS_PER_SLIDE} palabras) "
            "que explique el contenido de la imagen de forma didáctica. "
            "Responde SOLO con el texto de narración, sin títulos ni formato adicional."
        )

        respuesta = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=300,
            system=system_prompt,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": b64,
                            },
                        },
                        {"type": "text", "text": user_prompt},
                    ],
                }
            ],
        )

        texto = respuesta.content[0].text.strip()
        slides.append({"imagen": img_path.name, "texto": texto})
        print(f"    OK {len(texto.split())} palabras")

    guion = {
        "curso": nombre_curso,
        "contexto": prompt_contexto,
        "voz": "es-MX-DaliaNeural",
        "slides": slides,
    }

    ruta_guion = Path("cursos") / nombre_curso / "guion.json"
    ruta_guion.parent.mkdir(parents=True, exist_ok=True)
    ruta_guion.write_text(json.dumps(guion, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nGuion guardado en: {ruta_guion}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Uso: python scripts/generar_guion.py <nombre_curso> \"<contexto>\"")
        sys.exit(1)
    generar_guion(sys.argv[1], sys.argv[2])
