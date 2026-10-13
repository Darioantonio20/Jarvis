"""
Fase 1c (variante guiada) - Video con recuadros rojos y zoom
Usa Pillow para pre-renderizar frames anotados; FFmpeg los ensambla.

Requiere:
  cursos/<curso>/guion_guiado.json
  cursos/<curso>/imagenes/*.png   (originales)
  cursos/<curso>/audio/*.mp3      (generados por generar_voz.py)

Tipos de secuencia en guion_guiado.json:
  "full"     - imagen completa sin anotaciones
  "recuadro" - imagen con rectangulo rojo; campos: x_pct, y_pct, w_pct, h_pct
  "zoom"     - recorte ampliado; campos: cx_pct, cy_pct, w_pct, h_pct
               opcional: "con_recuadro": true  (borde rojo en el area del zoom)

Uso:
    python scripts/armar_video_guiado.py <nombre_curso>
"""

import sys
import json
import subprocess
import shutil
from pathlib import Path
from PIL import Image, ImageDraw

ANCHO  = 1920
ALTO   = 1080
GROSOR = 6
ROJO   = (220, 30, 30)


# ---------------------------------------------------------------------------
# Helpers de audio
# ---------------------------------------------------------------------------

def obtener_duracion_audio(ruta: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error",
         "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1",
         str(ruta)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


# ---------------------------------------------------------------------------
# Generadores de frames con Pillow
# ---------------------------------------------------------------------------

def escalar_a_1080p(img: Image.Image):
    """
    Escala la imagen para que quepa en 1920x1080 (letterbox negro).
    Devuelve (canvas_1080p, offset_x, offset_y, ancho_escalado, alto_escalado).
    """
    escala = min(ANCHO / img.width, ALTO / img.height)   # agranda o reduce
    copia = img.convert("RGB").resize(
        (round(img.width * escala), round(img.height * escala)), Image.LANCZOS)
    canvas = Image.new("RGB", (ANCHO, ALTO), (0, 0, 0))
    ox = (ANCHO - copia.width) // 2
    oy = (ALTO  - copia.height) // 2
    canvas.paste(copia, (ox, oy))
    return canvas, ox, oy, copia.width, copia.height


def frame_full(img: Image.Image) -> Image.Image:
    canvas, *_ = escalar_a_1080p(img)
    return canvas


def frame_recuadro(img: Image.Image,
                   x_pct: float, y_pct: float,
                   w_pct: float, h_pct: float) -> Image.Image:
    """Dibuja rectangulo rojo sobre la imagen escalada."""
    canvas, ox, oy, iw, ih = escalar_a_1080p(img)
    # Porcentajes relativos a la imagen original -> coordenadas en el canvas
    x = ox + int(x_pct * iw)
    y = oy + int(y_pct * ih)
    w = int(w_pct * iw)
    h = int(h_pct * ih)
    draw = ImageDraw.Draw(canvas)
    for t in range(GROSOR):
        draw.rectangle([x - t, y - t, x + w + t, y + h + t], outline=ROJO)
    return canvas


def frame_zoom(img: Image.Image,
               cx_pct: float, cy_pct: float,
               w_pct: float, h_pct: float,
               con_recuadro: bool = False) -> Image.Image:
    """Recorta y escala una region de la imagen original a 1920x1080."""
    w_o, h_o = img.size
    crop_w = int(w_pct * w_o)
    crop_h = int(h_pct * h_o)
    x = max(0, min(int(cx_pct * w_o) - crop_w // 2, w_o - crop_w))
    y = max(0, min(int(cy_pct * h_o) - crop_h // 2, h_o - crop_h))
    region = img.crop((x, y, x + crop_w, y + crop_h)).convert("RGB")
    if con_recuadro:
        draw = ImageDraw.Draw(region)
        m = 12
        for t in range(GROSOR):
            draw.rectangle(
                [m + t, m + t, region.width - m - t, region.height - m - t],
                outline=ROJO,
            )
    return region.resize((ANCHO, ALTO), Image.LANCZOS)


# ---------------------------------------------------------------------------
# Generador de frames por slide
# ---------------------------------------------------------------------------

def generar_frames_slide(slide: dict, img_orig: Image.Image,
                         dur_audio: float, carpeta_temp: Path,
                         nombre_base: str) -> list:
    """
    Genera las imagenes PNG de cada secuencia.
    Devuelve lista de (ruta_png, duracion_seg).
    """
    secuencias = slide.get("secuencias", [{"tipo": "full", "duracion_relativa": 1.0}])
    frames = []

    for j, seq in enumerate(secuencias):
        dur = round(seq.get("duracion_relativa", 1.0 / len(secuencias)) * dur_audio, 3)
        tipo = seq["tipo"]
        ruta = carpeta_temp / f"f_{nombre_base}_{j:02d}.png"
        nota = seq.get("nota", "")

        if tipo == "full":
            img = frame_full(img_orig)

        elif tipo == "recuadro":
            img = frame_recuadro(
                img_orig,
                seq["x_pct"], seq["y_pct"],
                seq["w_pct"], seq["h_pct"],
            )

        elif tipo == "zoom":
            img = frame_zoom(
                img_orig,
                seq["cx_pct"], seq["cy_pct"],
                seq["w_pct"], seq["h_pct"],
                con_recuadro=seq.get("con_recuadro", False),
            )

        else:
            img = frame_full(img_orig)

        img.save(ruta)
        frames.append((ruta, dur))
        print(f"    [{tipo:10s}] {ruta.name}  {dur:.1f}s  {nota}")

    return frames


# ---------------------------------------------------------------------------
# Ensamblado con FFmpeg (concat demuxer + concat audio)
# ---------------------------------------------------------------------------

def armar_video_guiado(nombre_curso: str) -> None:
    ruta_guion = Path("cursos") / nombre_curso / "guion_guiado.json"
    if not ruta_guion.exists():
        print(f"ERROR: No existe {ruta_guion}")
        sys.exit(1)

    guion  = json.loads(ruta_guion.read_text(encoding="utf-8"))
    slides = guion["slides"]

    carpeta_imagenes = Path("cursos") / nombre_curso / "imagenes"
    carpeta_audio    = Path("cursos") / nombre_curso / "audio"
    carpeta_video    = Path("cursos") / nombre_curso / "video"
    carpeta_temp     = Path("cursos") / nombre_curso / "_tmp_frames"

    carpeta_video.mkdir(parents=True, exist_ok=True)
    carpeta_temp.mkdir(exist_ok=True)

    ruta_salida = carpeta_video / f"{nombre_curso}_guiado.mp4"

    try:
        concat_lineas: list[str] = []
        audios: list[Path] = []

        for slide in slides:
            nombre_base = Path(slide["imagen"]).stem
            img_path    = carpeta_imagenes / slide["imagen"]
            audio_path  = carpeta_audio / f"{nombre_base}.mp3"

            for p, etiqueta in [(img_path, "Imagen"), (audio_path, "Audio")]:
                if not p.exists():
                    print(f"ERROR: {etiqueta} no encontrado: {p}")
                    sys.exit(1)

            dur_audio = obtener_duracion_audio(audio_path)
            img_orig  = Image.open(img_path)

            print(f"\nSlide {nombre_base}  ({dur_audio:.1f}s total):")
            frames = generar_frames_slide(slide, img_orig, dur_audio,
                                          carpeta_temp, nombre_base)
            audios.append(audio_path)

            for ruta_frame, dur in frames:
                # Ruta absoluta con / para que FFmpeg la encuentre correctamente
                ruta_abs = ruta_frame.resolve().as_posix()
                concat_lineas.append(f"file '{ruta_abs}'")
                concat_lineas.append(f"duration {dur:.3f}")

        # FFmpeg necesita el ultimo frame repetido para respetar su duracion
        if concat_lineas:
            concat_lineas.append(concat_lineas[-2])  # repite la ultima linea "file"

        concat_path = carpeta_temp / "concat_video.txt"
        concat_path.write_text("\n".join(concat_lineas), encoding="utf-8")

        # --- Comando FFmpeg ---
        # Entrada 0: concat demuxer (video); usar ruta absoluta
        # Entradas 1..N: archivos de audio por slide
        n_audio = len(audios)
        inputs_audio: list[str] = []
        for a in audios:
            inputs_audio += ["-i", str(a.resolve())]

        entradas_a  = "".join(f"[{i + 1}:a]" for i in range(n_audio))
        filtro_a    = f"{entradas_a}concat=n={n_audio}:v=0:a=1[aout]"

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", concat_path.resolve().as_posix(),
            *inputs_audio,
            "-filter_complex", filtro_a,
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",
            "-r", "25",
            ruta_salida.resolve().as_posix(),
        ]

        print("\nEjecutando FFmpeg...")
        resultado = subprocess.run(cmd, capture_output=True, text=True)
        if resultado.returncode != 0:
            print("ERROR en FFmpeg:")
            print(resultado.stderr[-3000:])
            sys.exit(1)

        size_mb = ruta_salida.stat().st_size / (1024 * 1024)
        print(f"\nVideo guiado: {ruta_salida}  ({size_mb:.1f} MB)")

    finally:
        if carpeta_temp.exists():
            shutil.rmtree(carpeta_temp)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/armar_video_guiado.py <nombre_curso>")
        sys.exit(1)
    armar_video_guiado(sys.argv[1])
