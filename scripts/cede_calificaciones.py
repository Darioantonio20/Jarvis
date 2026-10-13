"""
Fase 3 - Reporte de calificaciones de un curso en CEDE (Moodle).
Lee CEDE_URL y CEDE_TOKEN de .env y muestra, por cuestionario,
la calificacion de cada estudiante, la media y cuantos aprobaron.

Uso:
    python scripts/cede_calificaciones.py <courseid>

Ejemplo:
    python scripts/cede_calificaciones.py 3
"""

import os
import sys
import json
import urllib.parse
import urllib.request
from statistics import mean

from dotenv import load_dotenv


def llamar(funcion: str, **params) -> object:
    url = os.environ["CEDE_URL"].rstrip("/") + "/webservice/rest/server.php"
    datos = {"wstoken": os.environ["CEDE_TOKEN"], "wsfunction": funcion,
             "moodlewsrestformat": "json", **params}
    req = urllib.request.Request(url, data=urllib.parse.urlencode(datos).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.loads(r.read().decode("utf-8"))
    if isinstance(resp, dict) and "exception" in resp:
        raise RuntimeError(f"{funcion}: {resp.get('message')}")
    return resp


def reporte(courseid: int) -> None:
    datos = llamar("gradereport_user_get_grade_items", courseid=courseid)
    por_cuestionario = {}
    for usuario in datos.get("usergrades", []):
        for item in usuario["gradeitems"]:
            if item.get("itemmodule") != "quiz":
                continue
            q = por_cuestionario.setdefault(item["itemname"], {
                "max": item.get("grademax") or 10, "notas": []})
            if item.get("graderaw") is not None:
                q["notas"].append((usuario["userfullname"], float(item["graderaw"])))

    if not por_cuestionario:
        print("No hay cuestionarios en el curso.")
        return

    for nombre, q in por_cuestionario.items():
        print("=" * 60)
        print(f"Cuestionario: {nombre}")
        print("=" * 60)
        if not q["notas"]:
            print("  Aun ningun estudiante lo ha respondido.")
            continue
        for alumno, nota in sorted(q["notas"], key=lambda x: -x[1]):
            print(f"  {alumno:<35} {nota:5.2f} / {q['max']:.0f}")
        notas = [n for _, n in q["notas"]]
        aprobados = sum(1 for n in notas if n >= 8)
        print("-" * 60)
        print(f"  Respondieron : {len(notas)}")
        print(f"  Media        : {mean(notas):.2f} / {q['max']:.0f}")
        print(f"  Minima/Maxima: {min(notas):.2f} / {max(notas):.2f}")
        print(f"  Aprobados (>=8): {aprobados} de {len(notas)}")


if __name__ == "__main__":
    load_dotenv()
    if len(sys.argv) < 2:
        print("Uso: python scripts/cede_calificaciones.py <courseid>")
        sys.exit(1)
    reporte(int(sys.argv[1]))
