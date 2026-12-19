# Data Profiling CLI (`profiling.py`)

Herramienta de línea de comandos en Python para automatizar el peritaje inicial (*data profiling*) de archivos tabulares locales antes de ingerirlos o diseñar un ETL. Permite detectar rápido volumen, duplicados, nulos, posibles PKs y anomalías de calidad sin abrir el archivo ni explorar a mano.

## Características principales

- **Soporte multi-formato:** `.csv`, `.xlsx`, `.xls`, `.parquet` y `.json`.
- **Doble motor de ejecución:**
  - `pandas` (por defecto): análisis detallado de tipos, estadísticas numéricas, fechas y patrones de texto.
  - `duckdb` (`--duckdb`): perfilado de archivos `.csv` y `.parquet` grandes directo desde disco sin cargar todo en RAM.
- **Alertas automáticas:**
  - Duplicados exactos (`pct_duplicados > 0`).
  - Porcentaje alto de nulos (`> 20%`).
  - Strings vacíos o solo espacios.
  - Columnas constantes (1 solo valor único).
  - Valores negativos en columnas numéricas.
  - Fechas futuras (tanto en columnas `datetime` como en texto).
  - Formatos de fecha no ISO o mixtos en columnas `str`.
  - Formatos mezclados en posibles claves/IDs (ej. `9999` vs `AAA_9999` vs `AAA-9999`).
  - Caracteres especiales inesperados (posibles problemas de encoding).
- **Salida dual:** resumen rápido en consola + reporte estructurado en `.profiling.json` y documentación lista en `.profiling.md`.

## Requisitos

- Python 3.9+
- `pandas`
- Opcionales según formato o motor: `openpyxl` (`.xlsx` / `.xls`), `pyarrow` (`.parquet`), `duckdb` (archivos grandes con `--duckdb`)

## Instalación

```bash
git clone https://github.com/angelaboni/data-profiling-cli.git
cd data-profiling-cli

python -m venv venv
# Windows (Git Bash)
source venv/Scripts/activate
# Windows (PowerShell)
.\venv\Scripts\Activate.ps1
# Linux / Mac
source venv/bin/activate

pip install -r requirements.txt
```

## Uso

```bash
python profiling.py <ruta_archivo> [opciones]
```

### Opciones disponibles

| Flag | Descripción |
| :--- | :--- |
| `--duckdb` | Usa DuckDB para perfilar `.csv` o `.parquet` grandes directo desde disco. |
| `--limit <N>` | Limita la cantidad de filas a muestrear (solo con `pandas`). |
| `--sep <char>` | Separador para archivos CSV (default: `,`). |
| `--encoding <enc>` | Encoding para archivos CSV (default: `utf-8`). |
| `--out-dir <ruta>` | Carpeta de salida para los reportes (default: mismo directorio del archivo). |

### Ejemplos

```bash
# Archivo local estándar (genera .profiling.json y .profiling.md)
python profiling.py data/clientes.csv

# CSV con separador punto y coma y encoding latin-1
python profiling.py data/ventas.csv --sep ";" --encoding latin-1

# Archivo pesado con DuckDB
python profiling.py data/gigante.parquet --duckdb

# Guardar los reportes en una carpeta específica
python profiling.py data/clientes.csv --out-dir reportes/
```

## Salidas generadas

- **Consola:** fuente, motor utilizado, filas, columnas, duplicados exactos, alertas automáticas y lista de posibles PKs individuales.
- **JSON (`<archivo>.profiling.json`):** detalle completo de métricas y alertas por columna para consumo programático.
- **Markdown (`<archivo>.profiling.md`):** reporte legible listo para adjuntar en Pull Requests, repositorios o Confluence.

### Ejemplo de salida en consola

```text
=== PERITAJE: sample_bajas.xlsx (pandas) ===
Filas: 625 | Columnas: 4 | Duplicados: 0 (0.0%)

--- Alertas ---
  [!] FORMATO ID MIXTO [id_empleado]: 3 patrones detectados (['AAA-9999', 'AAA_9999', '9999']).
  [!] CONSTANTE [estado]: tiene 1 valor único.
  [!] CARACTERES ESPECIALES [estado]: se detectaron ['Ï'].
  [!] FECHA FUTURA [fecha_baja]: 16 fechas posteriores a hoy (máx: 2027-10-06).
  [!] NULOS ALTO [motivo_baja]: 34.4% nulos.

Posibles PKs: ['id_empleado']
```

## Troubleshooting

- **`UnicodeDecodeError` en CSV:** pasar `--encoding latin-1` (o el encoding que corresponda).
- **CSV leído en una sola columna:** ajustar el separador con `--sep ";"` o `--sep "\t"`.
- **Archivo muy grande / `MemoryError`:** usar `--duckdb` (en `.csv` / `.parquet`) o muestrear con `--limit` en `pandas`.
- **Extensión no soportada:** el script lanza `ValueError` si el formato no está contemplado (o si se usa `--duckdb` con un archivo distinto a `.csv`/`.parquet`).