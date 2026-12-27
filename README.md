# Data Quality Automation

Chequeos de calidad de datos que corren solos cada día en GitHub Actions y fallan si algún dato no cumple.

**Estado:** primera versión con reglas básicas sobre un CSV de ejemplo sintético. Además, una serie diaria de precios mayoristas con datos reales (ver más abajo).

## Qué valida
- Columnas requeridas presentes
- Sin nulos en columnas requeridas
- Sin duplicados en la clave (`order_id`)
- Sin montos negativos

Cada regla está en `src/check_quality.py`. Antes de presentarlo, explica por qué existe cada regla y qué pasaría si fallara.

## Ejecutar localmente
```bash
pip install -r requirements.txt
python src/check_quality.py data/sample_orders.csv
```

## Automatización
El workflow `.github/workflows/data-quality.yml` corre:
- Todos los días a las 08:00 (hora de Lima)
- En cada push a `main`
- Manualmente desde la pestaña Actions

El workflow `.github/workflows/gmml-serie-diaria.yml` corre todos los días a las 10:15 (hora de Lima) y guarda la serie en el repo.

## Datos
`data/sample_orders.csv` es **sintético**: no contiene datos reales.

## Serie diaria del Gran Mercado Mayorista de Lima
Fuente real: reportes diarios del Midagri publicados en gob.pe (datos de EMMSA, elaborados por el SIEA). Cada día, el workflow busca el reporte nuevo, lo lee, lo valida y lo agrega a `data/serie/gmml_precios_diarios.csv`. Los chequeos de cada reporte quedan en `data/calidad/`.

Reglas de calidad:
- La fecha escrita en el PDF debe coincidir con la fecha del archivo.
- Ningún producto se repite en un mismo día.
- Se avisa si hay menos de 50 o más de 120 productos, si el precio por kilo sale de 0,05 a 300 soles, o si un precio cambia más de 50 % frente a la fecha anterior.
- Un dato faltante queda vacío, nunca en cero.

Notas:
- Una nota 1 o 2 junto al nombre indica que el precio es el promedio de dos variedades de papa.
- Este reporte trae un solo precio mayorista por producto. No trae precio al consumidor ni detalle por mercado.

```bash
python src/gmml.py --listar   # qué reportes faltan, sin descargar
python src/gmml.py            # agrega los reportes nuevos
python -m pytest -q
```
Requiere `pdftotext` (paquete poppler-utils).

## Próximos pasos
- [x] Conectar una fuente real: reportes del Gran Mercado Mayorista de Lima (la sección de chequeos todavía usa el CSV de ejemplo)
- [ ] Notificar por Teams, Slack o correo cuando falle
- [ ] Guardar el historial de resultados
