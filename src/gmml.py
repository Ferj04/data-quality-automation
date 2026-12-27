"""Serie diaria de precios mayoristas del Gran Mercado Mayorista de Lima (GMML).

Fuente: reportes diarios en PDF que publica el Midagri en gob.pe. Cada corrida busca
los reportes que aún no están en la serie, los convierte en filas y los agrega.
Solo usa la biblioteca estándar y pdftotext (poppler-utils).

Uso:
    python src/gmml.py                          # agrega los reportes nuevos
    python src/gmml.py --listar                 # muestra qué bajaría, sin descargar PDF
    python src/gmml.py --desde 2026-01-01       # procesa desde una fecha (historial)
    python src/gmml.py --pdf RUTA --fecha AAAA-MM-DD   # procesa un PDF local
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

BASE = "https://www.gob.pe"
COLECCION = (BASE + "/institucion/midagri/colecciones/"
             "94874-reporte-de-ingreso-y-precios-en-el-gran-mercado-mayorista-de-lima-2026")
SERIE = Path("data/serie/gmml_precios_diarios.csv")
CALIDAD = Path("data/calidad")
MAX_PDF_BYTES = 5_000_000

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
         "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
         "noviembre": 11, "diciembre": 12}

UNIDADES = ("Atado Grande|Cajon Chico|Saco Chico|Kilogramo|Atado|Cajon|Docena|"
            "Ciento|Bolsa|Paquete|Unidad")
TOKEN = r"(?:\d+(?:\.\d+)?|:)"
RE_FILA = re.compile(
    rf"^(?P<nombre>.+?)\s+(?P<masa>{TOKEN}(?:\s+{TOKEN}){{3}})\s+"
    rf"(?P<unidad>{UNIDADES})\s+(?P<equiv>\d+(?:\.\d+)?)\s+"
    rf"(?P<precios>{TOKEN}(?:\s+{TOKEN}){{2}})$"
)
RE_FECHA_TEXTO = re.compile(r"(\d{1,2}) de ([a-z]+) de (\d{4})", re.IGNORECASE)
RE_MES_LISTA = re.compile(
    r"(/institucion/midagri/informes-publicaciones/\d+-reporte-de-ingreso-y-precios-"
    r"en-el-gran-mercado-mayorista-de-lima-gmml-([a-z]+)-(\d{4}))"
)
RE_PDF = re.compile(
    r'((?:https?:)?//cdn\.www\.gob\.pe/uploads/document/file/\d+/[^"\'\s<>]+?'
    r"-(\d{2})-(\d{2})-(\d{4})\.pdf)"
)
COLUMNAS = [
    "fecha", "producto", "nota_pie", "unidad", "equiv_kg",
    "masa_ayer_t", "masa_hoy_t", "masa_prom7d_t", "masa_prom4martes_t",
    "precio_ayer_s", "precio_hoy_s", "precio_prom7d_s", "precio_kg_hoy_s", "fuente_url",
]


# ---------- descubrimiento de reportes ----------

def bajar_texto(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", errors="replace")


def bajar_pdf(url: str, carpeta: Path) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        datos = resp.read(MAX_PDF_BYTES + 1)
    if len(datos) > MAX_PDF_BYTES:
        raise ValueError("El PDF es más grande de lo esperado; no se procesa")
    destino = carpeta / "reporte.pdf"
    destino.write_bytes(datos)
    return destino


def meses_disponibles(html: str) -> dict[tuple[int, int], str]:
    """Página mensual por (año, mes), leída de la colección de Midagri."""
    meses: dict[tuple[int, int], str] = {}
    for ruta, mes, anio in RE_MES_LISTA.findall(html):
        if mes in MESES:
            meses[(int(anio), MESES[mes])] = BASE + ruta
    return meses


def pdfs_del_mes(html: str) -> dict[dt.date, str]:
    """Reporte diario por fecha, leído de la página mensual."""
    pdfs: dict[dt.date, str] = {}
    for url, dia, mes, anio in RE_PDF.findall(html):
        if url.startswith("//"):
            url = "https:" + url
        pdfs.setdefault(dt.date(int(anio), int(mes), int(dia)), url)
    return pdfs


def pendientes(ultima: dt.date | None, desde: dt.date | None, maximo: int) -> list[tuple[dt.date, str]]:
    meses = meses_disponibles(bajar_texto(COLECCION))
    if desde:
        claves = [k for k in sorted(meses) if k >= (desde.year, desde.month)]
    elif ultima:
        claves = [k for k in sorted(meses) if k >= (ultima.year, ultima.month)]
    else:
        claves = sorted(meses)[-2:]
    encontrados: dict[dt.date, str] = {}
    for clave in claves:
        for fecha, url in pdfs_del_mes(bajar_texto(meses[clave])).items():
            encontrados.setdefault(fecha, url)
    if desde:
        lista = [(f, u) for f, u in sorted(encontrados.items()) if f >= desde]
    elif ultima:
        lista = [(f, u) for f, u in sorted(encontrados.items()) if f > ultima]
    else:
        lista = sorted(encontrados.items())
    # Primera corrida sin historial: se toman los más recientes. Después, los más antiguos
    # primero, para que la serie quede en orden.
    if not desde and not ultima:
        return lista[-maximo:]
    return lista[:maximo]


# ---------- lectura del PDF ----------

def fecha_del_texto(texto: str) -> dt.date:
    m = RE_FECHA_TEXTO.search(texto)
    if not m or m.group(2).lower() not in MESES:
        raise ValueError("No encuentro la fecha del reporte en el PDF")
    return dt.date(int(m.group(3)), MESES[m.group(2).lower()], int(m.group(1)))


def _num(token: str) -> float | None:
    return None if token == ":" else float(token)


def normalizar(linea: str) -> str:
    # Dos puntos pegados a un número son artefactos del PDF; dos puntos sueltos son "sin dato".
    l = re.sub(r"(?<=\d):", "", linea)
    l = re.sub(r"(?<!\d):", " : ", l)
    return re.sub(r"\s+", " ", l).strip()


def parsear_fila(linea: str) -> dict | None:
    m = RE_FILA.match(normalizar(linea))
    if not m:
        return None
    nombre = m["nombre"].strip(" :")
    nota = ""
    marca = re.search(r"\s(\d)/$", nombre)
    if marca:
        nota = marca.group(1)
        nombre = nombre[: marca.start()].strip()
    masa = [_num(t) for t in m["masa"].split()]
    precios = [_num(t) for t in m["precios"].split()]
    return {
        "producto": nombre,
        "nota_pie": nota,
        "unidad": m["unidad"],
        "equiv_kg": float(m["equiv"]),
        "masa_ayer_t": masa[0],
        "masa_hoy_t": masa[1],
        "masa_prom7d_t": masa[2],
        "masa_prom4martes_t": masa[3],
        "precio_ayer_s": precios[0],
        "precio_hoy_s": precios[1],
        "precio_prom7d_s": precios[2],
    }


def parsear_reporte(texto: str, url: str, fecha_esperada: dt.date | None):
    fecha = fecha_del_texto(texto)
    if fecha_esperada and fecha != fecha_esperada:
        raise ValueError(f"La fecha del PDF ({fecha}) no coincide con la esperada ({fecha_esperada})")
    filas, sin_leer = [], []
    for linea in texto.splitlines():
        fila = parsear_fila(linea)
        if fila:
            hoy = fila["precio_hoy_s"]
            fila["fecha"] = fecha.isoformat()
            fila["precio_kg_hoy_s"] = round(hoy / fila["equiv_kg"], 4) if hoy is not None else None
            fila["fuente_url"] = url
            filas.append(fila)
        elif re.search(rf"\b(?:{UNIDADES})\s+\d", linea):
            sin_leer.append(linea.strip())
    return fecha, filas, sin_leer


# ---------- calidad y guardado ----------

def calidad(filas: list[dict], previos: dict[str, float], fecha: dt.date) -> dict:
    productos = [f["producto"] for f in filas]
    if len(productos) != len(set(productos)):
        raise ValueError("Hay productos repetidos en el reporte")
    alertas = []
    if not 50 <= len(filas) <= 120:
        alertas.append(f"Número de productos inusual: {len(filas)}")
    for f in filas:
        kg = f["precio_kg_hoy_s"]
        if kg is not None and not 0.05 <= kg <= 300:
            alertas.append(f"Precio por kilo fuera de rango: {f['producto']} ({kg})")
        hoy, antes = f["precio_hoy_s"], previos.get(f["producto"])
        if hoy and antes and abs(hoy / antes - 1) > 0.5:
            alertas.append(f"Cambio mayor a 50 % frente a la fecha anterior: {f['producto']}")
    return {
        "fecha": fecha.isoformat(),
        "productos": len(filas),
        "sin_precio_hoy": sum(1 for f in filas if f["precio_hoy_s"] is None),
        "alertas": alertas,
    }


def leer_serie(ruta: Path = SERIE) -> list[dict]:
    if not ruta.exists():
        return []
    with ruta.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ultima_fecha(ruta: Path = SERIE) -> dt.date | None:
    fechas = [r["fecha"] for r in leer_serie(ruta)]
    return dt.date.fromisoformat(max(fechas)) if fechas else None


def precios_previos(antes_de: dt.date, ruta: Path = SERIE) -> dict[str, float]:
    filas = [r for r in leer_serie(ruta) if r["fecha"] < antes_de.isoformat() and r["precio_hoy_s"]]
    if not filas:
        return {}
    ultima = max(r["fecha"] for r in filas)
    return {r["producto"]: float(r["precio_hoy_s"]) for r in filas if r["fecha"] == ultima}


def guardar_fecha(filas: list[dict], fecha: dt.date, ruta: Path = SERIE) -> None:
    """Reemplaza la fecha si ya existe; así una corrida repetida no duplica filas."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    existentes = [r for r in leer_serie(ruta) if r["fecha"] != fecha.isoformat()]
    nuevas = [{c: ("" if f.get(c) is None else f[c]) for c in COLUMNAS} for f in filas]
    todas = sorted(existentes + nuevas, key=lambda r: (r["fecha"], r["producto"]))
    with ruta.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(todas)


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def procesar_pdf(pdf: Path, url: str, fecha_esperada: dt.date | None) -> dict:
    texto = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                           capture_output=True, text=True, check=True).stdout
    fecha, filas, sin_leer = parsear_reporte(texto, url, fecha_esperada)
    if not filas:
        raise ValueError("No encontré filas de productos en el PDF")
    informe = calidad(filas, precios_previos(fecha), fecha)
    if sin_leer:
        informe["alertas"].append(f"Filas con unidad que no se pudieron leer: {len(sin_leer)}")
    informe.update({"sha256_pdf": sha256(pdf), "fuente_url": url, "filas_no_leidas": sin_leer})
    guardar_fecha(filas, fecha)
    CALIDAD.mkdir(parents=True, exist_ok=True)
    (CALIDAD / f"{fecha.isoformat()}.json").write_text(
        json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    return informe


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listar", action="store_true", help="solo muestra los reportes pendientes")
    ap.add_argument("--desde", type=dt.date.fromisoformat, help="procesa desde esta fecha (AAAA-MM-DD)")
    ap.add_argument("--pdf", type=Path, help="procesa un PDF local")
    ap.add_argument("--fecha", type=dt.date.fromisoformat, help="fecha esperada del PDF local")
    ap.add_argument("--max", type=int, default=5, help="máximo de reportes por corrida")
    args = ap.parse_args(argv)

    if args.pdf:
        print(json.dumps(procesar_pdf(args.pdf, "local", args.fecha), ensure_ascii=False, indent=2))
        return 0

    pend = pendientes(ultima_fecha(), args.desde, args.max)
    if args.listar:
        for fecha, url in pend:
            print(fecha.isoformat(), url)
        print(f"{len(pend)} pendientes")
        return 0
    if not pend:
        print("Sin reportes nuevos")
        return 0
    for fecha, url in pend:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = bajar_pdf(url, Path(tmp))
            informe = procesar_pdf(pdf, url, fecha)
        print(fecha.isoformat(), informe["productos"], "productos,", len(informe["alertas"]), "alertas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
