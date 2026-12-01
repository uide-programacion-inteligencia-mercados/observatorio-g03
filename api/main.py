"""API del observatorio: lee el archivo data/indicadores_gNN.csv de tu repositorio.

Columnas esperadas: anio, codigo, indicador, valor.
No hace falta modificar este archivo.
"""
import re
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

RAIZ = Path(__file__).resolve().parent.parent
PATRON = re.compile(r"^indicadores_g\d\d\.csv$")


def buscar_archivo():
    """Busca en data/ el archivo indicadores_gNN.csv de tu grupo."""
    carpeta = RAIZ / "data"
    candidatos = sorted(p for p in carpeta.glob("*.csv") if PATRON.match(p.name))
    if not candidatos:
        raise RuntimeError("No encuentro data/indicadores_gNN.csv en tu repositorio.")
    return candidatos[0]


ARCHIVO = buscar_archivo()
GRUPO = ARCHIVO.stem.replace("indicadores_", "")
datos = pd.read_csv(ARCHIVO)
datos["anio"] = pd.to_numeric(datos["anio"], errors="coerce").astype("Int64")
datos["valor"] = pd.to_numeric(datos["valor"], errors="coerce")
datos = datos.dropna(subset=["anio", "valor"])

app = FastAPI(
    title=f"API del observatorio {GRUPO}",
    description="Consulta los indicadores de tu grupo y calcula su variación entre dos años.",
)


def filas_de(codigo: str):
    filas = datos[datos["codigo"] == codigo]
    if filas.empty:
        raise HTTPException(status_code=404, detail="Ese indicador no existe")
    return filas


@app.get("/", summary="Estado")
def estado():
    return {
        "estado": "ok",
        "grupo": GRUPO,
        "indicadores": int(datos["codigo"].nunique()),
        "registros": int(len(datos)),
        "anio_desde": int(datos["anio"].min()),
        "anio_hasta": int(datos["anio"].max()),
    }


@app.get("/indicadores", summary="Lista de indicadores (endpoint de datos)")
def lista_indicadores():
    resumen = (
        datos.groupby(["codigo", "indicador"])["anio"]
        .agg(["min", "max", "count"])
        .reset_index()
    )
    return [
        {
            "codigo": f["codigo"],
            "indicador": f["indicador"],
            "anio_desde": int(f["min"]),
            "anio_hasta": int(f["max"]),
            "datos": int(f["count"]),
        }
        for _, f in resumen.iterrows()
    ]


@app.get("/indicadores/{codigo}", summary="Serie de un indicador (endpoint de datos)")
def serie(codigo: str, anio_desde: int = Query(default=1900, ge=1900, le=2100)):
    filas = filas_de(codigo)
    filas = filas[filas["anio"] >= anio_desde].sort_values("anio")
    return {
        "codigo": codigo,
        "indicador": str(filas["indicador"].iloc[0]) if len(filas) else "",
        "datos": [{"anio": int(a), "valor": float(v)} for a, v in zip(filas["anio"], filas["valor"])],
    }


@app.get("/indicadores/{codigo}/variacion", summary="Variación entre dos años (endpoint que calcula)")
def variacion(
    codigo: str,
    anio_inicio: int = Query(ge=1900, le=2100),
    anio_fin: int = Query(ge=1900, le=2100),
):
    if anio_fin <= anio_inicio:
        raise HTTPException(status_code=422, detail="anio_fin debe ser mayor que anio_inicio")
    filas = filas_de(codigo).set_index("anio")["valor"]
    if anio_inicio not in filas.index or anio_fin not in filas.index:
        raise HTTPException(status_code=404, detail="No hay dato de ese indicador en alguno de esos años")
    inicio, fin = float(filas[anio_inicio]), float(filas[anio_fin])
    return {
        "codigo": codigo,
        "anio_inicio": anio_inicio,
        "anio_fin": anio_fin,
        "valor_inicio": round(inicio, 4),
        "valor_fin": round(fin, 4),
        "cambio": round(fin - inicio, 4),
        "cambio_pct": round((fin - inicio) / abs(inicio) * 100, 2) if inicio != 0 else None,
    }
