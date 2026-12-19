# Data Profiling CLI (`profiling.py`)

*[Versión en español](README.es.md)*

A Python command-line tool to automate initial *data profiling* for local tabular files before ingesting them or designing an ETL pipeline. It helps you quickly identify volume, duplicates, nulls, candidate primary keys, and data quality anomalies without opening the file or exploring it manually.

## Key Features

* **Multi-format support:** `.csv`, `.xlsx`, `.xls`, `.parquet`, and `.json`.
* **Dual execution engine:**
  * `pandas` (default): detailed analysis of data types, numeric statistics, dates, and text patterns.
  * `duckdb` (`--duckdb`): profiles large `.csv` and `.parquet` files directly from disk without loading everything into RAM.
* **Automated alerts:**
  * Exact duplicates (`pct_duplicados > 0`).
  * High null percentage (`> 20%`).
  * Empty or whitespace-only strings.
  * Constant columns (only 1 unique value).
  * Negative values in numeric columns.
  * Future dates (in both `datetime` and string columns).
  * Non-ISO or mixed date formats in string columns.
  * Mixed formats in candidate keys/IDs (e.g., `9999` vs `AAA_9999` vs `AAA-9999`).
  * Unexpected special characters (possible encoding issues).
* **Dual output:** quick console summary + structured `.profiling.json` report and ready-to-share `.profiling.md` documentation.

## Requirements

* Python 3.9+
* `pandas`
* Optional depending on format or engine: `openpyxl` (`.xlsx` / `.xls`), `pyarrow` (`.parquet`), `duckdb` (large files with `--duckdb`)

## Installation

```bash
git clone https://github.com/YOUR_USERNAME/data-profiling-cli.git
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

## Usage

```bash
python profiling.py <file_path> [options]
```

### Available Options

| Flag | Description |
| :--- | :--- |
| `--duckdb` | Uses DuckDB to profile large `.csv` or `.parquet` files directly from disk. |
| `--limit <N>` | Limits the number of rows to sample (`pandas` only). |
| `--sep <char>` | Delimiter for CSV files (default: `,`). |
| `--encoding <enc>` | Encoding for CSV files (default: `utf-8`). |
| `--out-dir <path>` | Output directory for generated reports (default: same directory as input file). |

### Examples

```bash
# Standard local file (generates .profiling.json and .profiling.md)
python profiling.py data/customers.csv

# CSV with semicolon delimiter and latin-1 encoding
python profiling.py data/sales.csv --sep ";" --encoding latin-1

# Large file with DuckDB
python profiling.py data/large_dataset.parquet --duckdb

# Save reports to a specific folder
python profiling.py data/customers.csv --out-dir reports/
```

## Generated Outputs

* **Console:** source name, engine used, rows, columns, exact duplicates, automated alerts, and candidate single-column PKs.
* **JSON (`<file>.profiling.json`):** full breakdown of column metrics and alerts for programmatic consumption.
* **Markdown (`<file>.profiling.md`):** clean, readable report ready to attach to Pull Requests, repositories, or Confluence.

### Sample Console Output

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

* **`UnicodeDecodeError` on CSV:** pass `--encoding latin-1` (or the appropriate encoding).
* **CSV read into a single column:** adjust the delimiter with `--sep ";"` or `--sep "\t"`.
* **Very large file / `MemoryError`:** use `--duckdb` (for `.csv` / `.parquet`) or sample with `--limit` in `pandas`.
* **Unsupported extension:** the script raises `ValueError` if the file format is not supported (or if `--duckdb` is used with a format other than `.csv`/`.parquet`).