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

Formato y estilo (ver estilo_video.py):
  formato="desktop" (1920x1080) o "movil" (1080x1920, estilo TikTok)
  subtitulos=True/False  (por defecto: solo en movil)
  avatar=ruta a una foto de la persona que presenta (opcional)
Si no existe guion_guiado.json se usa guion.json mostrando cada imagen completa.

Uso:
    python scripts/armar_video_guiado.py <nombre_curso> [desktop|movil] [ruta_avatar]
"""

import sys
import json
import subprocess
import shutil
from pathlib import Path
from PIL import Image, ImageDraw

try:
    from scripts.estilo_video import (FORMATOS, FPS, componer, escribir_subtitulos,
                                      niveles_de_voz, generar_frames_avatar,
                                      buscar_clip_cierre, agregar_cierre)
except ImportError:  # ejecutado directamente desde scripts/
    from estilo_video import (FORMATOS, FPS, componer, escribir_subtitulos,
                              niveles_de_voz, generar_frames_avatar,
                              buscar_clip_cierre, agregar_cierre)

ANCHO  = 1920
ALTO   = 1080
FONDO_DIFUMINADO = False
RESERVA_DERECHA = 0.0   # desktop con avatar: franja libre a la derecha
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
    return componer(img, ANCHO, ALTO, FONDO_DIFUMINADO, RESERVA_DERECHA)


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
    canvas, *_ = componer(region, ANCHO, ALTO, FONDO_DIFUMINADO, RESERVA_DERECHA)
    return canvas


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

def armar_video_guiado(nombre_curso: str, formato: str = "desktop",
                       subtitulos: bool | None = None, avatar: str | None = None,
                       cierre: bool = True) -> Path:
    global ANCHO, ALTO, FONDO_DIFUMINADO, RESERVA_DERECHA
    if formato not in FORMATOS:
        print(f"ERROR: formato '{formato}' no valido. Usa: {', '.join(FORMATOS)}")
        sys.exit(1)
    ANCHO, ALTO = FORMATOS[formato]
    FONDO_DIFUMINADO = formato == "movil" or bool(avatar)
    RESERVA_DERECHA = 0.21 if (formato == "desktop" and avatar) else 0.0
    if subtitulos is None:
        subtitulos = formato == "movil"
    if avatar and not Path(avatar).exists():
        print(f"ERROR: No existe la foto del avatar: {avatar}")
        sys.exit(1)

    carpeta_curso = Path("cursos") / nombre_curso
    ruta_guion = carpeta_curso / "guion_guiado.json"
    ruta_textos = carpeta_curso / "guion.json"
    textos = {}
    if ruta_textos.exists():
        for sl in json.loads(ruta_textos.read_text(encoding="utf-8"))["slides"]:
            textos[sl["imagen"]] = sl.get("texto", "")

    if ruta_guion.exists():
        slides = json.loads(ruta_guion.read_text(encoding="utf-8"))["slides"]
    elif textos:
        slides = [{"imagen": img, "secuencias": [{"tipo": "full", "duracion_relativa": 1.0}]}
                  for img in textos]
    else:
        print(f"ERROR: No existe {ruta_guion} ni {ruta_textos}")
        sys.exit(1)

    carpeta_imagenes = Path("cursos") / nombre_curso / "imagenes"
    carpeta_audio    = Path("cursos") / nombre_curso / "audio"
    carpeta_video    = Path("cursos") / nombre_curso / "video"
    carpeta_temp     = Path("cursos") / nombre_curso / "_tmp_frames"

    carpeta_video.mkdir(parents=True, exist_ok=True)
    carpeta_temp.mkdir(exist_ok=True)

    sufijo = "_guiado" if formato == "desktop" else "_movil"
    if avatar:
        sufijo += "_avatar"
    ruta_salida = carpeta_video / f"{nombre_curso}{sufijo}.mp4"
    print(f"Formato: {formato} ({ANCHO}x{ALTO})  subtitulos: {'si' if subtitulos else 'no'}"
          f"  avatar: {'si' if avatar else 'no'}")

    try:
        concat_lineas: list[str] = []
        audios: list[Path] = []
        textos_dur: list = []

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
            textos_dur.append((textos.get(slide["imagen"], ""), dur_audio))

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
        filtros = [f"{entradas_a}concat=n={n_audio}:v=0:a=1[aout]",
                   f"[0:v]fps={FPS},format=yuv420p[v0]"]
        ultimo = "v0"
        extra_inputs: list[str] = []

        if avatar:
            duracion_total = sum(d for _, d in textos_dur)
            total_frames = int(duracion_total * FPS) + FPS
            print("\nAnimando avatar con la voz...")
            niveles = niveles_de_voz(audios, total_frames)
            patron, ax, ay = generar_frames_avatar(Path(avatar), niveles, ANCHO, ALTO,
                                                   carpeta_temp / "avatar")
            extra_inputs = ["-framerate", str(FPS), "-i", patron]
            idx = 1 + n_audio
            filtros.append(f"[{ultimo}][{idx}:v]overlay={ax}:{ay}:eof_action=pass[v1]")
            ultimo = "v1"

        if subtitulos and any(t for t, _ in textos_dur):
            escribir_subtitulos(textos_dur, ANCHO, ALTO, carpeta_temp / "subs.ass",
                                hay_avatar=bool(avatar))
            # ruta relativa: FFmpeg se ejecuta dentro de carpeta_temp
            filtros.append(f"[{ultimo}]subtitles=subs.ass[v2]")
            ultimo = "v2"

        filtro_a = ";".join(filtros)

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", concat_path.resolve().as_posix(),
            *inputs_audio,
            *extra_inputs,
            "-filter_complex", filtro_a,
            "-map", f"[{ultimo}]",
            "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",
            # el video termina justo cuando termina la voz (sin imagen sobrante)
            "-t", f"{sum(obtener_duracion_audio(a) for a in audios):.3f}",
            "-r", "25",
            ruta_salida.resolve().as_posix(),
        ]

        print("\nEjecutando FFmpeg...")
        resultado = subprocess.run(cmd, capture_output=True, text=True,
                                   cwd=str(carpeta_temp))
        if resultado.returncode != 0:
            print("ERROR en FFmpeg:")
            print(resultado.stderr[-3000:])
            sys.exit(1)

        clip = buscar_clip_cierre(formato) if cierre else None
        if clip:
            print("Agregando clip de cierre: " + clip.name.encode("ascii", "replace").decode())
            agregar_cierre(ruta_salida, clip, ANCHO, ALTO)

        size_mb = ruta_salida.stat().st_size / (1024 * 1024)
        print(f"\nVideo guiado: {ruta_salida}  ({size_mb:.1f} MB)")
        return ruta_salida

    finally:
        if carpeta_temp.exists():
            shutil.rmtree(carpeta_temp)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/armar_video_guiado.py <nombre_curso> [desktop|movil] [ruta_avatar]")
        sys.exit(1)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    armar_video_guiado(sys.argv[1],
                       sys.argv[2] if len(sys.argv) > 2 else "desktop",
                       avatar=sys.argv[3] if len(sys.argv) > 3 else None)
