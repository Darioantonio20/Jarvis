"""Genera en voces/ una muestra de cada voz en espanol disponible en edge-tts.

Uso: python scripts/generar_muestras_voz.py   (las muestras que ya existen se omiten)
"""
import asyncio
import html
from pathlib import Path

import edge_tts

import generar_voz  # noqa: F401  (al importarlo activa el certificado de la red de oficina)

SALIDA = Path(__file__).resolve().parent.parent / "voces"
TEXTO = ("Hola, soy {n}. Te doy la bienvenida a este curso. Para comenzar, entra a la "
         "plataforma con tu usuario y da clic en Nuevo registro. ¿Listo? ¡Vamos a empezar!")
PAISES = {
    "MX": "Mexico", "US": "Estados Unidos (latino)", "CO": "Colombia", "PE": "Peru",
    "AR": "Argentina", "BO": "Bolivia", "CL": "Chile", "CR": "Costa Rica", "CU": "Cuba",
    "DO": "Rep. Dominicana", "EC": "Ecuador", "ES": "Espana", "GQ": "Guinea Ecuatorial",
    "GT": "Guatemala", "HN": "Honduras", "NI": "Nicaragua", "PA": "Panama",
    "PR": "Puerto Rico", "PY": "Paraguay", "SV": "El Salvador", "UY": "Uruguay",
    "VE": "Venezuela",
}


def ficha(v: dict) -> dict:
    voz = v["ShortName"]
    idioma, pais, resto = voz.split("-", 2)
    multi = "Multilingual" in resto
    nombre = resto.replace("Multilingual", "").replace("Neural", "")
    genero = "hombre" if v["Gender"] == "Male" else "mujer"
    if multi:
        grupo, origen = "1_multilingues", f"multilingue ({idioma}-{pais})"
    else:
        origen = PAISES.get(pais, pais)
        grupo = "2_mexico_y_latino_eeuu" if pais in ("MX", "US") else "3_otros_paises"
    etiqueta = "multilingue" if multi else origen.split(" (")[0].replace(". ", "_").replace(" ", "_")
    archivo = f"{genero}_{nombre}_{etiqueta}.mp3".lower()
    return dict(voz=voz, nombre=nombre, genero=genero, origen=origen, grupo=grupo,
                ruta=SALIDA / grupo / archivo)


async def grabar(f: dict, turno: asyncio.Semaphore) -> None:
    if f["ruta"].exists() and f["ruta"].stat().st_size > 0:
        return
    f["ruta"].parent.mkdir(parents=True, exist_ok=True)
    async with turno:
        for intento in range(5):
            try:
                await edge_tts.Communicate(TEXTO.format(n=f["nombre"]), f["voz"]).save(str(f["ruta"]))
                return
            except Exception as e:
                f["ruta"].unlink(missing_ok=True)
                error = type(e).__name__
                await asyncio.sleep(3 + 3 * intento)
    print(f"  FALLO {f['voz']}: {error}")


def escribir_indice(fichas: list) -> None:
    filas, grupo = [], None
    for f in fichas:
        if f["grupo"] != grupo:
            grupo = f["grupo"]
            filas.append(f'<tr><th colspan="4">{grupo[2:].replace("_", " ").upper()}</th></tr>')
        src = f["ruta"].relative_to(SALIDA).as_posix()
        filas.append(f'<tr><td><b>{html.escape(f["nombre"])}</b><br>{f["genero"]}, {html.escape(f["origen"])}</td>'
                     f'<td><audio controls preload="none" src="{src}"></audio></td><td><code>{f["voz"]}</code></td></tr>')
    (SALIDA / "catalogo.html").write_text(
        '<!doctype html><html lang="es"><meta charset="utf-8"><title>Voces de Jarvis</title>'
        '<style>body{font:16px sans-serif;max-width:860px;margin:2em auto;padding:0 1em}'
        'td{padding:8px;border-bottom:1px solid #ddd}th{text-align:left;padding:20px 8px 6px;color:#a6213a}</style>'
        '<h1>Voces disponibles en Jarvis</h1><p>Escucha la muestra y dile a Claude el nombre de la voz, '
        'o copia el c&oacute;digo en el campo <code>voz</code> de <code>guion.json</code>. '
        'Todas son voces sint&eacute;ticas (neuronales) de Microsoft, no grabaciones de personas.</p>'
        f'<table>{"".join(filas)}</table></html>', encoding="utf-8")


async def main() -> None:
    voces = [v for v in await edge_tts.list_voices()
             if v["Locale"].startswith("es-") or "Multilingual" in v["ShortName"]]
    fichas = sorted((ficha(v) for v in voces), key=lambda f: (f["grupo"], f["genero"], f["origen"], f["nombre"]))
    turno = asyncio.Semaphore(4)
    await asyncio.gather(*(grabar(f, turno) for f in fichas))
    fichas = [f for f in fichas if f["ruta"].exists()]
    escribir_indice(fichas)
    print(f"{len(fichas)} de {len(voces)} voces en {SALIDA}")


if __name__ == "__main__":
    asyncio.run(main())
