"""
Fase 1c – Imágenes + audio → video MP4 1080p con transiciones suaves
Requiere FFmpeg en el PATH.

Uso:
    python scripts/armar_video.py <nombre_curso>

Ejemplo:
    python scripts/armar_video.py intro_excel

Resultado:
    cursos/<nombre_curso>/video/<nombre_curso>.mp4
"""

import sys
import json
import subprocess
import tempfile
import shutil
from pathlib import Path


# Duración del crossfade entre slides (segundos)
TRANSICION_SEG = 0.5

# Resolución final del video
ANCHO = 1920
ALTO = 1080


def obtener_duracion_audio(ruta_audio: Path) -> float:
    """Devuelve la duración en segundos de un archivo de audio usando ffprobe."""
    resultado = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(ruta_audio),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(resultado.stdout.strip())


def construir_filtro_video(duraciones: list[float], n: int) -> str:
    """
    Construye el filtro FFmpeg para escalar cada imagen al tiempo de su audio
    y agregar crossfades entre slides.
    """
    # Paso 1: escalar cada stream de video a 1080p con padding negro
    partes = []
    for i in range(n):
        partes.append(
            f"[{i}:v]scale={ANCHO}:{ALTO}:force_original_aspect_ratio=decrease,"
            f"pad={ANCHO}:{ALTO}:(ow-iw)/2:(oh-ih)/2:black,"
            f"setsar=1,fps=25[v{i}]"
        )

    if n == 1:
        partes.append(f"[v0]null[vout]")
        return ";".join(partes)

    # Paso 2: encadenar crossfades
    # El offset de cada crossfade es: suma de duraciones anteriores - TRANSICION_SEG
    etiqueta_anterior = "v0"
    offset_acumulado = 0.0

    for i in range(1, n):
        offset_acumulado += duraciones[i - 1] - TRANSICION_SEG
        etiqueta_nueva = f"xf{i}" if i < n - 1 else "vout"
        partes.append(
            f"[{etiqueta_anterior}][v{i}]xfade=transition=fade:"
            f"duration={TRANSICION_SEG}:offset={offset_acumulado:.3f}[{etiqueta_nueva}]"
        )
        etiqueta_anterior = etiqueta_nueva

    return ";".join(partes)


def armar_video(nombre_curso: str) -> None:
    ruta_guion = Path("cursos") / nombre_curso / "guion.json"
    if not ruta_guion.exists():
        print(f"ERROR: No existe {ruta_guion}")
        sys.exit(1)

    guion = json.loads(ruta_guion.read_text(encoding="utf-8"))
    slides = guion["slides"]

    carpeta_imagenes = Path("cursos") / nombre_curso / "imagenes"
    carpeta_audio = Path("cursos") / nombre_curso / "audio"
    carpeta_video = Path("cursos") / nombre_curso / "video"
    carpeta_video.mkdir(parents=True, exist_ok=True)

    ruta_salida = carpeta_video / f"{nombre_curso}.mp4"

    # Verificar que existan imagen y audio para cada slide
    imagenes = []
    audios = []
    duraciones = []

    for slide in slides:
        nombre_base = Path(slide["imagen"]).stem
        img = carpeta_imagenes / slide["imagen"]
        aud = carpeta_audio / f"{nombre_base}.mp3"

        if not img.exists():
            print(f"ERROR: Imagen no encontrada: {img}")
            sys.exit(1)
        if not aud.exists():
            print(f"ERROR: Audio no encontrado: {aud}. Ejecuta primero generar_voz.py")
            sys.exit(1)

        duracion = obtener_duracion_audio(aud)
        imagenes.append(img)
        audios.append(aud)
        duraciones.append(duracion)
        print(f"  Slide {nombre_base}: {duracion:.1f}s")

    n = len(slides)
    print(f"\nArmando video con {n} slide(s)...")

    # Construir inputs de FFmpeg
    inputs = []
    for i in range(n):
        # Cada imagen se "reproduce" durante la duración de su audio + la transición
        dur_con_overlap = duraciones[i] + (TRANSICION_SEG if i < n - 1 else 0)
        inputs += ["-loop", "1", "-t", f"{dur_con_overlap:.3f}", "-i", str(imagenes[i])]
    for aud in audios:
        inputs += ["-i", str(aud)]

    filtro_v = construir_filtro_video(duraciones, n)

    # Mezclar todos los audios en secuencia
    entradas_audio = "".join(f"[{n + j}:a]" for j in range(n))
    filtro_a = f"{entradas_audio}concat=n={n}:v=0:a=1[aout]"

    filtro_complejo = f"{filtro_v};{filtro_a}"

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filtro_complejo,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-pix_fmt", "yuv420p",
        str(ruta_salida),
    ]

    print("Ejecutando FFmpeg (puede tardar un momento)...")
    resultado = subprocess.run(cmd, capture_output=True, text=True)

    if resultado.returncode != 0:
        print("ERROR en FFmpeg:")
        print(resultado.stderr[-2000:])
        sys.exit(1)

    size_mb = ruta_salida.stat().st_size / (1024 * 1024)
    print(f"\nVideo generado: {ruta_salida}  ({size_mb:.1f} MB)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/armar_video.py <nombre_curso>")
        sys.exit(1)
    armar_video(sys.argv[1])
