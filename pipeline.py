"""
Jarvis – Orquestador Fase 1
Ejecuta el pipeline completo: imágenes → guion → voz → video

Uso:
    python pipeline.py <nombre_curso> "<contexto_del_curso>"

Ejemplo:
    python pipeline.py intro_excel "Curso básico de Excel para empleados de gobierno"

Opciones:
    --solo-guion    Solo genera el guion.json (no voz ni video)
    --solo-voz      Solo genera audios (requiere guion.json existente)
    --solo-video    Solo arma el video (requiere imagenes y audios)
    --desde-guion   Salta la generación del guion, usa el guion.json existente
    --guiado        Genera video con recuadros/zoom usando guion_guiado.json

Opciones del video guiado:
    --formato desktop|movil   Horizontal 1920x1080 (defecto) o vertical 1080x1920 (TikTok)
    --subtitulos / --sin-subtitulos   Subtitulos grandes (por defecto solo en movil)
    --avatar <foto>           Foto de la persona que presenta, animada con la voz
    --sin-cierre              No agregar el clip de cierre (por defecto siempre se agrega)
"""

import sys
import argparse
from pathlib import Path

# Añadir la carpeta raíz al path para importar los scripts
sys.path.insert(0, str(Path(__file__).parent))

from scripts.generar_guion import generar_guion
from scripts.generar_voz import generar_voz
from scripts.armar_video import armar_video
from scripts.armar_video_guiado import armar_video_guiado


def main():
    parser = argparse.ArgumentParser(
        description="Jarvis – Pipeline Fase 1: imágenes → guion → voz → video"
    )
    parser.add_argument("curso", help="Nombre de la carpeta del curso en cursos/")
    parser.add_argument("contexto", nargs="?", default="", help="Descripción del curso para Claude")

    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--solo-guion", action="store_true")
    grupo.add_argument("--solo-voz", action="store_true")
    grupo.add_argument("--solo-video", action="store_true")
    grupo.add_argument("--desde-guion", action="store_true",
                       help="Salta la generación del guion, usa el existente")
    grupo.add_argument("--guiado", action="store_true",
                       help="Video con recuadros/zoom usando guion_guiado.json")

    parser.add_argument("--formato", choices=["desktop", "movil"], default="desktop",
                        help="desktop (1920x1080) o movil (1080x1920, estilo TikTok)")
    sub = parser.add_mutually_exclusive_group()
    sub.add_argument("--subtitulos", dest="subtitulos", action="store_true", default=None)
    sub.add_argument("--sin-subtitulos", dest="subtitulos", action="store_false")
    parser.add_argument("--avatar", help="Foto de la persona que presenta el video")
    parser.add_argument("--sin-cierre", action="store_true",
                        help="No agregar el clip institucional de 'Clip Fin Videos' al final")

    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"  Jarvis - Fase 1  |  Curso: {args.curso}")
    print(f"{'='*50}\n")

    if args.solo_guion:
        if not args.contexto:
            print("ERROR: --solo-guion requiere un contexto.")
            sys.exit(1)
        generar_guion(args.curso, args.contexto)

    elif args.solo_voz:
        generar_voz(args.curso)

    elif args.solo_video:
        armar_video(args.curso)

    elif args.desde_guion:
        print("[Paso 2/3] Generando voz...")
        generar_voz(args.curso)
        print("\n[Paso 3/3] Armando video...")
        armar_video(args.curso)

    elif args.guiado:
        print("[Paso 1/2] Generando voz (si falta)...")
        generar_voz(args.curso)
        print("\n[Paso 2/2] Armando video guiado (recuadros + zoom)...")
        ruta = armar_video_guiado(args.curso, args.formato, args.subtitulos, args.avatar,
                                  cierre=not args.sin_cierre)
        print(f"\n{'='*50}")
        print(f"  Video: {ruta.as_posix()}")
        print(f"{'='*50}\n")

    else:
        # Pipeline completo
        if not args.contexto:
            print("ERROR: Debes proporcionar el contexto del curso.")
            print('Ejemplo: python pipeline.py intro_excel "Curso básico de Excel"')
            sys.exit(1)

        print("[Paso 1/3] Generando guion con Claude...")
        generar_guion(args.curso, args.contexto)

        print("\n[Paso 2/3] Generando voz con edge-tts...")
        generar_voz(args.curso)

        print("\n[Paso 3/3] Armando video con FFmpeg...")
        armar_video(args.curso)

        print(f"\n{'='*50}")
        print(f"  Pipeline completado.")
        print(f"  Video: cursos/{args.curso}/video/{args.curso}.mp4")
        print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
