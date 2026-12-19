# Data Profiling — `fuente_excel_bajas.xlsx`

- **Generado:** 2026-12-19T14:19:10+00:00
- **Motor:** `pandas`
- **Filas:** 625
- **Columnas:** 4
- **Memoria:** 0.04 MB
- **Duplicados exactos:** 0 (0.0%)
- **Posibles PKs individuales:** id_empleado

## Alertas automáticas
- FORMATO ID MIXTO [id_empleado]: 3 patrones detectados (['AA-9999', 'AAA_9999', '9999']).
- CONSTANTE [estado]: tiene 1 valor único.
- CARACTERES ESPECIALES [estado]: se detectaron ['Ï'].
- FECHA FUTURA [fecha_baja]: 16 fechas posteriores a hoy (máx: 2027-10-06).
- NULOS ALTO [motivo_baja]: 34.4% nulos.

## Detalle por columna
| Columna | Tipo | % Nulos | Vacíos str | Únicos | % Unicidad | PK? | Constante? |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: | :---: |
| `id_empleado` | `str` | 0.0% | 0 | 625 | 100.0% | Sí | No |
| `estado` | `str` | 0.0% | 0 | 1 | 0.16% | No | Sí |
| `fecha_baja` | `str` | 0.0% | 0 | 576 | 92.16% | No | No |
| `motivo_baja` | `str` | 34.4% | 0 | 4 | 0.64% | No | No |
