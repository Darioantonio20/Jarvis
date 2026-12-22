# Jarvis – Guía para Claude Code

## Quién escribe el guion
**Claude Code lee las imágenes directamente** y escribe `cursos/<curso>/guion.json`.
No se usa la Anthropic API ni ninguna clave externa para esta tarea.

Flujo correcto:
1. El usuario pone imágenes en `cursos/<curso>/imagenes/`.
2. El usuario le pide a Claude Code (esta sesión) que genere el guion.
3. Claude Code lee cada imagen con la herramienta Read y escribe `guion.json` a mano.
4. Se ejecuta: `python pipeline.py <curso> --desde-guion`

El script `scripts/generar_guion.py` existe como alternativa autónoma
(requiere `ANTHROPIC_API_KEY` en `.env`), pero NO es el flujo principal.

## Estructura del proyecto
```
C:\Jarvis\
├── cursos\<nombre>\
│   ├── imagenes\      01.png, 02.png ...  (entrada)
│   ├── guion.json                          (escrito por Claude Code)
│   ├── audio\         01.mp3, 02.mp3 ...  (generado por edge-tts)
│   └── video\         <nombre>.mp4        (generado por FFmpeg)
├── scripts\
│   ├── generar_guion.py   (alternativa API; NO es el flujo principal)
│   ├── generar_voz.py     (edge-tts, voz es-MX-DaliaNeural)
│   └── armar_video.py     (FFmpeg, 1080p, crossfade 0.5 s)
├── pipeline.py            (orquestador)
├── requirements.txt
├── .env                   (API keys; nunca en git)
└── .gitignore
```

## Formato de guion.json
```json
{
  "curso": "nombre_del_curso",
  "contexto": "Descripción breve del curso",
  "voz": "es-MX-DaliaNeural",
  "slides": [
    { "imagen": "01.png", "texto": "Narración en español de México, 2-4 frases." },
    { "imagen": "02.png", "texto": "Narración en español de México, 2-4 frases." }
  ]
}
```

## Comandos principales
```bash
# Pipeline completo desde guion ya escrito por Claude Code:
python pipeline.py <curso> --desde-guion

# Video guiado (recuadros rojos + zoom, para principiantes):
python pipeline.py <curso> --guiado

# Solo voz (requiere guion.json):
python pipeline.py <curso> --solo-voz

# Solo video plano (requiere imagenes + audio):
python pipeline.py <curso> --solo-video
```

## Formato del video (desktop / movil-TikTok) y presentador animado
Opciones de `--guiado` (codigo en `scripts/estilo_video.py`, todo gratis y local):
```bash
# Horizontal 1920x1080 (por defecto)
python pipeline.py <curso> --guiado
# Vertical 1080x1920 estilo TikTok/Reels: fondo difuminado + subtitulos grandes
python pipeline.py <curso> --guiado --formato movil
# Con presentador: foto de la persona en un circulo que se mueve con la voz
python pipeline.py <curso> --guiado --formato movil --avatar ruta/foto.png
# Subtitulos: por defecto solo en movil; forzar con --subtitulos o quitar con --sin-subtitulos
```
- Salida: `video/<curso>_guiado.mp4` (desktop) o `video/<curso>_movil.mp4`; con avatar se agrega `_avatar`.
- Los subtitulos salen del `texto` de `guion.json`, repartidos en frases cortas.
- Si no existe `guion_guiado.json`, se usa `guion.json` mostrando cada imagen completa.
- El avatar NO mueve la boca (no hay IA de lip-sync: la GPU de esta PC, Quadro P620 2 GB,
  no alcanza). Solo late, sube y se balancea con el volumen de la voz.
- Usar solo fotos de personas que dieron su permiso.
- Desktop con avatar: la imagen se reduce a la izquierda y el avatar ocupa una franja a la derecha.

## Clip de cierre (SIEMPRE al final)
Todo video guiado termina con el clip institucional de `C:\Jarvis\Clip Fin Videos`:
el archivo que dice `VERTICAL` para `--formato movil` y `HORIZONTAL` para desktop.
Se agrega solo; para omitirlo usar `--sin-cierre`.

## Voces
- Catalogo con muestra de cada voz: `voces/catalogo.html` (51 voces). Se regenera con
  `python scripts/generar_muestras_voz.py`.
- `velocidad` opcional en guion.json (general o por slide), ej. `"-10%"`.
- Escribir como suena lo que la voz lee mal: "gob" -> "góp", "mx" -> "eme equis", "S2" -> "ese dos", "RFC" -> "erre efe ce".
- `voz` en guion.json (edge-tts, voces neuronales naturales):
  - `en-US-AndrewMultilingualNeural` (hombre, la mas natural; habla espanol)
  - `es-US-AlonsoNeural` (hombre, latino neutro) / `es-MX-JorgeNeural` (hombre, Mexico)
  - `es-MX-DaliaNeural` (mujer, Mexico)
- La red de la oficina (firewall chiapas.gob.mx) inspecciona HTTPS: `generar_voz.py` acepta
  `certs/red_chiapas_gob_mx.pem` SOLO para edge-tts. Para pip usar `--cert` con certifi + ese .pem.
- Microsoft a veces corta peticiones seguidas: se reintenta 4 veces y, si falla, se usa la voz
  de Windows (Raul hombre / Sabina mujer, `scripts/tts_windows.ps1`), que suena robotica.
- Nombres que la voz pronuncia mal: escribirlos como suenan (ej. "Johana" -> "Yoana").
- Audio grabado por una persona: un archivo por diapositiva en `audio/01.mp3, 02.mp3...`;
  si ya existen, Jarvis no genera voz y usa la grabacion.

## Presentaciones .pptx
Para hacer videos desde un PowerPoint: exportar diapositivas a PNG 1920x1080 y su texto
con PowerPoint (COM, instalado en esta PC); elegir las diapositivas, copiarlas a
`cursos/<curso>/imagenes/` y escribir guion.json.

## Video guiado: tipos de secuencia (guion_guiado.json)
Claude Code crea `guion_guiado.json` mirando las imágenes y estimando coordenadas.
Porcentajes relativos a las dimensiones originales de cada imagen,
escritos como FRACCION 0-1 (ej. 0.25 = 25%), nunca como 0-100.

| tipo | descripción | campos requeridos |
|------|-------------|-------------------|
| `full` | imagen completa sin anotaciones | — |
| `recuadro` | rectángulo rojo sobre el área clave | x_pct, y_pct, w_pct, h_pct |
| `zoom` | recorte ampliado de una zona | cx_pct, cy_pct, w_pct, h_pct |
| `zoom` + `con_recuadro: true` | zoom con borde rojo | ídem + con_recuadro |

Cada secuencia tiene `duracion_relativa` (suma 1.0 por slide). La duración real
se calcula multiplicando por la duración del audio de ese slide.

## Notas de compatibilidad Windows
- Los scripts usan solo caracteres ASCII en los print() (no emojis ni símbolos Unicode)
  porque la terminal Windows (cp1252) los rechaza.
- FFmpeg y edge-tts deben estar en el PATH.

## Fases del proyecto
- [x] Fase 1: imágenes → guion → voz → video local
- [ ] Fase 2: subida automática a YouTube
- [ ] Fase 3: publicación en CEDE (Moodle local → producción)
- [ ] Fase 4: servidor MCP + skill "Jarvis"
