"""
Fase 1b – guion.json → archivos de audio .mp3
Usa edge-tts con la voz es-MX-DaliaNeural.

Uso:
    python scripts/generar_voz.py <nombre_curso>

Ejemplo:
    python scripts/generar_voz.py intro_excel
"""

import sys
import json
import asyncio
from pathlib import Path

import edge_tts


async def sintetizar_slide(texto: str, voz: str, ruta_salida: Path) -> None:
    communicate = edge_tts.Communicate(texto, voz)
    await communicate.save(str(ruta_salida))


def generar_voz(nombre_curso: str) -> None:
    ruta_guion = Path("cursos") / nombre_curso / "guion.json"
    if not ruta_guion.exists():
        print(f"ERROR: No existe {ruta_guion}. Ejecuta primero generar_guion.py")
        sys.exit(1)

    guion = json.loads(ruta_guion.read_text(encoding="utf-8"))
    voz = guion.get("voz", "es-MX-DaliaNeural")
    slides = guion["slides"]

    carpeta_audio = Path("cursos") / nombre_curso / "audio"
    carpeta_audio.mkdir(parents=True, exist_ok=True)

    print(f"Generando {len(slides)} audio(s) con voz '{voz}'...")

    async def procesar_todos():
        for i, slide in enumerate(slides, start=1):
            nombre_base = Path(slide["imagen"]).stem   # "01", "02", ...
            ruta_audio = carpeta_audio / f"{nombre_base}.mp3"

            if ruta_audio.exists():
                print(f"  {ruta_audio.name} ya existe, se omite.")
                continue

            print(f"  Sintetizando slide {i}/{len(slides)}: {ruta_audio.name}...")
            await sintetizar_slide(slide["texto"], voz, ruta_audio)
            print(f"    OK guardado")

    asyncio.run(procesar_todos())
    print(f"\nAudios guardados en: {carpeta_audio}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/generar_voz.py <nombre_curso>")
        sys.exit(1)
    generar_voz(sys.argv[1])
