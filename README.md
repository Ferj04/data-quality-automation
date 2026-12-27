# Data Quality Automation

Chequeos de calidad de datos que corren solos cada día en GitHub Actions y fallan si algún dato no cumple.

**Estado:** primera versión con reglas básicas sobre un CSV de ejemplo sintético.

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

## Datos
`data/sample_orders.csv` es **sintético**: no contiene datos reales.

## Próximos pasos
- [ ] Conectar una fuente real (datos abiertos) en lugar del CSV de ejemplo
- [ ] Notificar por Teams, Slack o correo cuando falle
- [ ] Guardar el historial de resultados
