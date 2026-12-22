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
import subprocess
from pathlib import Path

import ssl
import edge_tts

# La red del gobierno (firewall chiapas.gob.mx) inspecciona HTTPS con su propio
# certificado. Si existe certs/red_chiapas_gob_mx.pem, se acepta SOLO para edge-tts.
CERT_RED = Path(__file__).resolve().parent.parent / "certs" / "red_chiapas_gob_mx.pem"
if CERT_RED.exists():
    try:
        from edge_tts import network as _red
        _red.SSL_CTX.load_verify_locations(str(CERT_RED))
        _red.SSL_CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
    except Exception:
        pass


VOCES_MASCULINAS = ("Jorge", "Gerardo", "Liberto", "Alvaro", "Raul", "Pablo")
SCRIPT_TTS = Path(__file__).resolve().parent / "tts_windows.ps1"


def sintetizar_windows(texto: str, ruta_salida: Path, voz: str = "") -> None:
    """
    Respaldo sin internet: voz es-MX instalada en Windows + FFmpeg.
    Voz de hombre (Raul) si la voz pedida es masculina; si no, de mujer (Sabina).
    """
    voz_win = "Raul" if any(m in voz for m in VOCES_MASCULINAS) else "Sabina"
    ruta_wav = ruta_salida.with_suffix(".wav")
    ruta_txt = ruta_salida.with_suffix(".txt")
    ruta_txt.write_text(texto, encoding="utf-8")
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(SCRIPT_TTS), str(ruta_txt.resolve()),
                        str(ruta_wav.resolve()), voz_win],
                       check=True, capture_output=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ruta_wav),
                        "-codec:a", "libmp3lame", "-q:a", "2", str(ruta_salida)], check=True)
    finally:
        ruta_wav.unlink(missing_ok=True)
        ruta_txt.unlink(missing_ok=True)


async def sintetizar_slide(texto: str, voz: str, ruta_salida: Path, velocidad: str = "+0%") -> None:
    # Microsoft corta a veces peticiones seguidas: se reintenta antes de usar Windows
    error = None
    for intento in range(4):
        try:
            await edge_tts.Communicate(texto, voz, rate=velocidad).save(str(ruta_salida))
            await asyncio.sleep(1.5)
            return
        except Exception as e:
            error = e
            ruta_salida.unlink(missing_ok=True)
            if "Certificate" in type(e).__name__:
                break   # sin conexion segura no tiene caso reintentar
            await asyncio.sleep(4 + 4 * intento)
    print(f"    edge-tts fallo ({type(error).__name__}); usando voz de Windows")
    sintetizar_windows(texto, ruta_salida, voz)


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

            if ruta_audio.exists() and ruta_audio.stat().st_size > 0:
                print(f"  {ruta_audio.name} ya existe, se omite.")
                continue

            print(f"  Sintetizando slide {i}/{len(slides)}: {ruta_audio.name}...")
            await sintetizar_slide(slide["texto"], voz, ruta_audio,
                                   slide.get("velocidad", guion.get("velocidad", "+0%")))
            print(f"    OK guardado")

    asyncio.run(procesar_todos())
    print(f"\nAudios guardados en: {carpeta_audio}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/generar_voz.py <nombre_curso>")
        sys.exit(1)
    generar_voz(sys.argv[1])
