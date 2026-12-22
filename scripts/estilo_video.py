"""
Estilo del video guiado: formato (desktop / movil), subtitulos estilo TikTok
y presentador animado (foto de una persona que se mueve con la voz).

Todo es gratis y local: Pillow + FFmpeg, sin IA ni GPU.
Lo usa armar_video_guiado.py; no se ejecuta por separado.
"""

import math
import array
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

FORMATOS = {
    "desktop": (1920, 1080),   # horizontal: YouTube, CEDE, computadora
    "movil":   (1080, 1920),   # vertical: TikTok, Reels, Shorts
}
FPS = 25


# ---------------------------------------------------------------------------
# Composicion de la imagen en el lienzo
# ---------------------------------------------------------------------------

def componer(img: Image.Image, ancho: int, alto: int, fondo_difuminado: bool,
             reservar_derecha: float = 0.0):
    """
    Ajusta la imagen dentro del lienzo sin deformarla.
    Desktop: franjas negras. Movil: fondo con la misma imagen difuminada.
    reservar_derecha: fraccion del ancho que se deja libre a la derecha (para el avatar).
    Devuelve (lienzo, offset_x, offset_y, ancho_escalado, alto_escalado).
    """
    img = img.convert("RGB")
    util = ancho * (1 - reservar_derecha - (0.05 if reservar_derecha else 0))
    escala = min(util / img.width, alto * (0.9 if reservar_derecha else 1) / img.height)
    copia = img.resize((round(img.width * escala), round(img.height * escala)), Image.LANCZOS)

    if fondo_difuminado:
        escala_f = max(ancho / img.width, alto / img.height)
        fondo = img.resize((math.ceil(img.width * escala_f), math.ceil(img.height * escala_f)))
        fx, fy = (fondo.width - ancho) // 2, (fondo.height - alto) // 2
        fondo = fondo.crop((fx, fy, fx + ancho, fy + alto)).filter(ImageFilter.GaussianBlur(30))
        lienzo = Image.blend(fondo, Image.new("RGB", (ancho, alto), (0, 0, 0)), 0.45)
    else:
        lienzo = Image.new("RGB", (ancho, alto), (0, 0, 0))

    ox, oy = (int(util) - copia.width) // 2, (alto - copia.height) // 2
    if reservar_derecha:
        ox = int(ancho * 0.03)
    if fondo_difuminado and copia.height < alto * 0.6:
        oy = int(alto * 0.18)   # vertical: captura arriba, deja espacio a subtitulos y avatar
    lienzo.paste(copia, (ox, oy))
    return lienzo, ox, oy, copia.width, copia.height


# ---------------------------------------------------------------------------
# Subtitulos estilo TikTok (.ass quemado con FFmpeg)
# ---------------------------------------------------------------------------

def _tiempo_ass(seg: float) -> str:
    cs = int(round(seg * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _trozos(texto: str, max_palabras: int) -> list:
    palabras = texto.split()
    trozos, actual = [], []
    for p in palabras:
        actual.append(p)
        if len(actual) >= max_palabras or p.endswith((".", ",", "?", "!", ":", ";")):
            trozos.append(" ".join(actual))
            actual = []
    if actual:
        trozos.append(" ".join(actual))
    return trozos


def escribir_subtitulos(textos_y_duraciones: list, ancho: int, alto: int,
                        ruta: Path, hay_avatar: bool) -> None:
    """
    textos_y_duraciones: [(texto_del_slide, duracion_audio_seg), ...] en orden.
    Reparte cada texto en frases cortas, con tiempo proporcional a su longitud.
    """
    vertical = alto > ancho
    tam = 78 if vertical else 54
    max_palabras = 4 if vertical else 7
    # Movil: debajo de la captura (anclado arriba, al 55% de la altura).
    # Desktop: abajo al centro (un poco mas arriba si hay avatar en la esquina).
    alineacion = 8 if vertical else 2
    margen_v = int(alto * (0.55 if vertical else (0.09 if hay_avatar else 0.07)))

    cabecera = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {ancho}\nPlayResY: {alto}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: TikTok,Arial,{tam},&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,0,0,1,{6 if vertical else 4},2,{alineacion},60,60,{margen_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    eventos, t = [], 0.0
    for texto, dur in textos_y_duraciones:
        trozos = _trozos(texto or "", max_palabras)
        total = sum(len(x) for x in trozos) or 1
        inicio = t
        for trozo in trozos:
            d = dur * len(trozo) / total
            # pequeno "pop" al aparecer cada frase
            efecto = r"{\fscx85\fscy85\t(0,120,\fscx100\fscy100)}"
            eventos.append(f"Dialogue: 0,{_tiempo_ass(inicio)},{_tiempo_ass(inicio + d)},"
                           f"TikTok,,0,0,0,,{efecto}{trozo.upper()}")
            inicio += d
        t += dur

    ruta.write_text(cabecera + "\n".join(eventos) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Presentador animado (foto que se mueve con la voz)
# ---------------------------------------------------------------------------

def niveles_de_voz(audios: list, total_frames: int) -> list:
    """Volumen (0..1) de la voz por cada frame del video, ya suavizado."""
    entradas = []
    for a in audios:
        entradas += ["-i", str(Path(a).resolve())]
    n = len(audios)
    filtro = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]"
    tasa = 8000
    r = subprocess.run(
        ["ffmpeg", "-v", "error", *entradas, "-filter_complex", filtro, "-map", "[a]",
         "-ac", "1", "-ar", str(tasa), "-f", "s16le", "-"],
        capture_output=True, check=True,
    )
    muestras = array.array("h")
    muestras.frombytes(r.stdout)
    por_frame = tasa // FPS

    niveles = []
    for f in range(total_frames):
        trozo = muestras[f * por_frame:(f + 1) * por_frame]
        rms = math.sqrt(sum(x * x for x in trozo) / len(trozo)) if trozo else 0.0
        niveles.append(rms)
    tope = sorted(niveles)[int(len(niveles) * 0.95)] or 1.0 if niveles else 1.0

    suave, prev = [], 0.0
    for v in niveles:
        v = min(v / tope, 1.0)
        prev = prev * 0.55 + v * 0.45   # sube rapido, baja suave
        suave.append(prev)
    return suave


def _avatar_circular(ruta_foto: Path, diametro: int) -> Image.Image:
    foto = Image.open(ruta_foto).convert("RGB")
    lado = min(foto.size)
    x, y = (foto.width - lado) // 2, (foto.height - lado) // 2
    foto = foto.crop((x, y, x + lado, y + lado)).resize((diametro, diametro), Image.LANCZOS)

    borde = max(6, diametro // 30)
    total = diametro + 2 * borde
    avatar = Image.new("RGBA", (total, total), (0, 0, 0, 0))
    ImageDraw.Draw(avatar).ellipse([0, 0, total - 1, total - 1], fill=(255, 255, 255, 255))
    mascara = Image.new("L", (diametro, diametro), 0)
    ImageDraw.Draw(mascara).ellipse([0, 0, diametro - 1, diametro - 1], fill=255)
    avatar.paste(foto, (borde, borde), mascara)
    return avatar


def generar_frames_avatar(ruta_foto: Path, niveles: list, ancho: int, alto: int,
                          carpeta: Path):
    """
    Genera un PNG transparente por frame con el avatar animado.
    Devuelve (patron_de_archivos, x, y) para el overlay de FFmpeg.
    """
    vertical = alto > ancho
    diametro = int(ancho * (0.34 if vertical else 0.14))
    base = _avatar_circular(ruta_foto, diametro)
    caja = int(base.width * 1.25)   # espacio para que crezca sin recortarse

    carpeta.mkdir(parents=True, exist_ok=True)
    for i, nivel in enumerate(niveles):
        t = i / FPS
        escala = 1.0 + 0.10 * nivel + 0.015 * math.sin(t * 2.2)      # late con la voz
        angulo = 3.0 * math.sin(t * 1.7) * (0.4 + nivel)             # balanceo suave
        salto = -int(caja * 0.05 * nivel)                            # sube al hablar
        lado = int(base.width * escala)
        img = base.resize((lado, lado), Image.BICUBIC).rotate(angulo, resample=Image.BICUBIC)
        lienzo = Image.new("RGBA", (caja, caja), (0, 0, 0, 0))
        lienzo.paste(img, ((caja - lado) // 2, (caja - lado) // 2 + salto), img)
        lienzo.save(carpeta / f"av_{i:05d}.png", compress_level=1)

    margen = int(ancho * 0.03)
    x = ancho - caja - margen
    y = alto - caja - (int(alto * 0.06) if vertical else margen)
    return (carpeta / "av_%05d.png").resolve().as_posix(), x, y


# ---------------------------------------------------------------------------
# Clip de cierre institucional
# ---------------------------------------------------------------------------

CARPETA_CIERRE = Path(__file__).resolve().parent.parent / "Clip Fin Videos"


def buscar_clip_cierre(formato: str):
    """Clip de 'Clip Fin Videos' segun formato: VERTICAL (movil) u HORIZONTAL (desktop)."""
    clave = "VERTICAL" if formato == "movil" else "HORIZONTAL"
    if CARPETA_CIERRE.exists():
        for f in sorted(CARPETA_CIERRE.glob("*.mp4")):
            if clave in f.stem.upper():
                return f
    return None


# segundos en negro al inicio del clip antes de que aparezca la firma
RECORTE_INICIO_CIERRE = 1.0


def agregar_cierre(video: Path, clip: Path, ancho: int, alto: int) -> None:
    """Pega el clip al final del video, ajustado al mismo tamano, fps y audio."""
    temporal = video.with_name(video.stem + "_tmpcierre.mp4")
    norm_v = (f"scale={ancho}:{alto}:force_original_aspect_ratio=decrease,"
              f"pad={ancho}:{alto}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS},format=yuv420p")
    norm_a = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
    filtro = (f"[0:v]{norm_v}[v0];[1:v]{norm_v}[v1];"
              f"[0:a]{norm_a}[a0];[1:a]{norm_a}[a1];"
              f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-ss", str(RECORTE_INICIO_CIERRE), "-i", str(clip),
         "-filter_complex", filtro, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(temporal)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        temporal.unlink(missing_ok=True)
        raise RuntimeError("No se pudo agregar el clip de cierre:\n" + r.stderr[-2000:])
    temporal.replace(video)
