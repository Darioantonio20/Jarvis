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
