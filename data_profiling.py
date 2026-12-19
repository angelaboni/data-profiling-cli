import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# Umbrales de alertas automáticas
NULL_ALERT_THRESHOLD = 20.0  # %
DATE_DETECTION_THRESHOLD = 0.8  # 80% de valores no nulos deben parecer fecha
ALLOWED_NON_ASCII = set("áéíóúÁÉÍÓÚñÑüÜ°")

ISO_PATTERNS = {
    "ISO_DATE (YYYY-MM-DD)": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    "ISO_DATETIME": re.compile(
        r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$"
    ),
}

NON_ISO_PATTERNS = {
    "SLASH_DMY_OR_MDY (XX/XX/YYYY)": re.compile(r"^\d{1,2}/\d{1,2}/\d{4}(\s+\d{1,2}:\d{2}(:\d{2})?)?$"),
    "DASH_DMY_OR_MDY (XX-XX-YYYY)": re.compile(r"^\d{1,2}-\d{1,2}-\d{4}(\s+\d{1,2}:\d{2}(:\d{2})?)?$"),
    "SLASH_YMD (YYYY/MM/DD)": re.compile(r"^\d{4}/\d{2}/\d{2}(\s+\d{1,2}:\d{2}(:\d{2})?)?$"),
    "COMPACT_YMD (YYYYMMDD)": re.compile(r"^\d{8}$"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Data Profiling automatizado para archivos locales (pandas / DuckDB)."
    )
    parser.add_argument(
        "target",
        help="Ruta al archivo local (.csv, .xlsx, .xls, .parquet, .json).",
    )
    parser.add_argument(
        "--duckdb",
        action="store_true",
        help="Usa DuckDB para perfilar CSV/Parquet grandes directo desde disco sin cargar todo en RAM.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Límite de filas a muestrear (solo con pandas).",
    )
    parser.add_argument(
        "--sep",
        default=",",
        help="Separador para archivos CSV (default: ',').",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="Encoding para archivos CSV (default: 'utf-8').",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Carpeta de salida para los reportes .json y .md.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Lectura local (Pandas)
# ---------------------------------------------------------------------------
def load_local_pandas(file_path: str, sep: str, encoding: str, limit: int | None) -> pd.DataFrame:
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == ".csv":
        return pd.read_csv(path, sep=sep, encoding=encoding, nrows=limit, low_memory=False)
    elif ext in {".xlsx", ".xls"}:
        return pd.read_excel(path, nrows=limit)
    elif ext == ".parquet":
        df = pd.read_parquet(path)
        return df.head(limit) if limit else df
    elif ext == ".json":
        df = pd.read_json(path)
        return df.head(limit) if limit else df
    else:
        raise ValueError(f"Formato no soportado: {ext}")


# ---------------------------------------------------------------------------
# Helpers de validación de texto / fechas / IDs
# ---------------------------------------------------------------------------
def mask_pattern(val: str) -> str:
    """Convierte letras a 'A' y dígitos a '9' para detectar formatos mezclados en IDs."""
    return re.sub(r"[A-Za-z]", "A", re.sub(r"\d", "9", val))


def detect_date_formats(series: pd.Series) -> dict | None:
    """Detecta si una columna de texto contiene fechas y evalúa sus formatos."""
    clean = series.dropna().astype(str).str.strip()
    clean = clean[clean != ""]
    if clean.empty:
        return None

    sample = clean.head(5000)
    total = len(sample)

    iso_counts: dict[str, int] = {}
    non_iso_counts: dict[str, int] = {}
    matched = 0

    for val in sample:
        found = False
        for name, pattern in ISO_PATTERNS.items():
            if pattern.match(val):
                iso_counts[name] = iso_counts.get(name, 0) + 1
                matched += 1
                found = True
                break
        if not found:
            for name, pattern in NON_ISO_PATTERNS.items():
                if pattern.match(val):
                    non_iso_counts[name] = non_iso_counts.get(name, 0) + 1
                    matched += 1
                    break

    if (matched / total) < DATE_DETECTION_THRESHOLD:
        return None

    all_formats = {**iso_counts, **non_iso_counts}
    return {
        "es_fecha_str": True,
        "pct_match": round((matched / total) * 100, 2),
        "formatos_detectados": all_formats,
        "tiene_no_iso": bool(non_iso_counts),
        "formatos_mixtos": len(all_formats) > 1,
    }


# ---------------------------------------------------------------------------
# Motor de profiling: Pandas
# ---------------------------------------------------------------------------
def profile_dataframe(df: pd.DataFrame, source_name: str) -> dict:
    total_rows = len(df)
    exact_duplicates = int(df.duplicated().sum())
    now_ts = pd.Timestamp.now(tz=None)

    report = {
        "fuente": source_name,
        "motor": "pandas",
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "filas": total_rows,
        "columnas": len(df.columns),
        "duplicados_exactos": exact_duplicates,
        "pct_duplicados": round((exact_duplicates / total_rows) * 100, 2) if total_rows else 0.0,
        "memoria_mb": round(df.memory_usage(deep=True).sum() / (1024 ** 2), 2),
        "alertas": [],
        "detalle_columnas": [],
    }

    if exact_duplicates > 0:
        report["alertas"].append(
            f"DUPLICADOS: {exact_duplicates:,} filas exactas duplicadas ({report['pct_duplicados']}%)."
        )

    for col in df.columns:
        series = df[col]
        nulls = int(series.isna().sum())
        pct_nulls = round((nulls / total_rows) * 100, 2) if total_rows else 0.0
        n_unique = int(series.nunique(dropna=True))

        is_text = series.dtype == "object" or pd.api.types.is_string_dtype(series)
        empty_str = 0
        if is_text:
            empty_str = int(series.dropna().astype(str).str.strip().eq("").sum())

        col_info = {
            "columna": str(col),
            "dtype": str(series.dtype),
            "nulos": nulls,
            "pct_nulos": pct_nulls,
            "vacios_str": empty_str,
            "unicos": n_unique,
            "pct_unicidad": round((n_unique / total_rows) * 100, 2) if total_rows else 0.0,
            "posible_pk": bool(total_rows > 0 and nulls == 0 and empty_str == 0 and n_unique == total_rows),
            "constante": bool(n_unique <= 1),
        }

        if pct_nulls > NULL_ALERT_THRESHOLD:
            report["alertas"].append(f"NULOS ALTO [{col}]: {pct_nulls}% nulos.")
        if empty_str > 0:
            report["alertas"].append(f"STRINGS VACIOS [{col}]: {empty_str:,} valores vacíos o espacios.")
        if col_info["constante"] and total_rows > 0:
            report["alertas"].append(f"CONSTANTE [{col}]: tiene {n_unique} valor único.")

        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            clean = series.dropna()
            if not clean.empty:
                neg = int((clean < 0).sum())
                col_info["min"] = float(clean.min())
                col_info["max"] = float(clean.max())
                col_info["media"] = round(float(clean.mean()), 4)
                col_info["mediana"] = float(clean.median())
                col_info["ceros"] = int((clean == 0).sum())
                col_info["negativos"] = neg
                if neg > 0:
                    report["alertas"].append(f"NEGATIVOS [{col}]: {neg:,} valores negativos.")
        elif pd.api.types.is_datetime64_any_dtype(series):
            clean = series.dropna()
            if not clean.empty:
                fmin, fmax = clean.min(), clean.max()
                col_info["fecha_min"] = str(fmin)
                col_info["fecha_max"] = str(fmax)
                fmax_naive = fmax.tz_localize(None) if getattr(fmax, "tzinfo", None) else fmax
                if fmax_naive > now_ts:
                    futuras = int((clean.apply(lambda x: x.tz_localize(None) if getattr(x, "tzinfo", None) else x) > now_ts).sum())
                    report["alertas"].append(
                        f"FECHA FUTURA [{col}]: {futuras:,} fechas posteriores a hoy (máx: {fmax_naive})."
                    )
        else:
            clean = series.dropna().astype(str)
            if not clean.empty:
                lengths = clean.str.len()
                col_info["len_min"] = int(lengths.min())
                col_info["len_max"] = int(lengths.max())
                col_info["top_3"] = {str(k): int(v) for k, v in clean.value_counts().head(3).items()}

                sample_text = clean.head(5000)

                # 1. Detección de caracteres especiales / posibles problemas de encoding
                raros = sorted(
                    set(ch for val in sample_text for ch in val if ord(ch) > 127 and ch not in ALLOWED_NON_ASCII)
                )
                if raros:
                    col_info["caracteres_especiales"] = raros
                    report["alertas"].append(
                        f"CARACTERES ESPECIALES [{col}]: se detectaron {raros}."
                    )

                # 2. Formatos mezclados en posibles PKs / IDs
                if col_info["posible_pk"] and is_text:
                    patterns = sample_text.map(mask_pattern).value_counts()
                    if len(patterns) > 1:
                        col_info["patrones_id"] = {str(k): int(v) for k, v in patterns.items()}
                        report["alertas"].append(
                            f"FORMATO ID MIXTO [{col}]: {len(patterns)} patrones detectados ({list(patterns.index[:3])})."
                        )

                # 3. Detección de fechas en columnas string + validación de fechas futuras
                date_info = detect_date_formats(series)
                if date_info:
                    col_info["deteccion_fecha"] = date_info
                    fmts = ", ".join(date_info["formatos_detectados"].keys())
                    if date_info["formatos_mixtos"]:
                        report["alertas"].append(
                            f"FORMATO FECHA MIXTO [{col}]: múltiples formatos detectados ({fmts})."
                        )
                    if date_info["tiene_no_iso"]:
                        report["alertas"].append(
                            f"FORMATO FECHA NO ISO [{col}]: contiene valores fuera de estándar ISO ({fmts})."
                        )

                    parsed_dates = pd.to_datetime(clean, errors="coerce", format="mixed")
                    valid_dates = parsed_dates.dropna()
                    if not valid_dates.empty:
                        fmin, fmax = valid_dates.min(), valid_dates.max()
                        col_info["fecha_min"] = str(fmin.date())
                        col_info["fecha_max"] = str(fmax.date())
                        futuras = int((valid_dates > now_ts).sum())
                        if futuras > 0:
                            report["alertas"].append(
                                f"FECHA FUTURA [{col}]: {futuras:,} fechas posteriores a hoy (máx: {fmax.date()})."
                            )

        report["detalle_columnas"].append(col_info)

    return report


# ---------------------------------------------------------------------------
# Motor de profiling: DuckDB (archivos grandes directo desde disco)
# ---------------------------------------------------------------------------
def profile_with_duckdb(file_path: str, sep: str) -> dict:
    import duckdb

    path = Path(file_path)
    ext = path.suffix.lower()
    if ext == ".csv":
        read_expr = f"read_csv_auto('{path.as_posix()}', sep='{sep}', sample_size=-1)"
    elif ext == ".parquet":
        read_expr = f"read_parquet('{path.as_posix()}')"
    else:
        raise ValueError("--duckdb solo soporta archivos .csv y .parquet.")

    con = duckdb.connect()
    total_rows = con.execute(f"SELECT COUNT(*) FROM {read_expr}").fetchone()[0]
    distinct_rows = con.execute(f"SELECT COUNT(*) FROM (SELECT DISTINCT * FROM {read_expr})").fetchone()[0]
    exact_duplicates = total_rows - distinct_rows
    schema = con.execute(f"DESCRIBE SELECT * FROM {read_expr}").fetchall()

    report = {
        "fuente": path.name,
        "motor": "duckdb",
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "filas": int(total_rows),
        "columnas": len(schema),
        "duplicados_exactos": int(exact_duplicates),
        "pct_duplicados": round((exact_duplicates / total_rows) * 100, 2) if total_rows else 0.0,
        "memoria_mb": None,
        "alertas": [],
        "detalle_columnas": [],
    }

    if exact_duplicates > 0:
        report["alertas"].append(
            f"DUPLICADOS: {exact_duplicates:,} filas exactas duplicadas ({report['pct_duplicados']}%)."
        )

    for row in schema:
        col_name, col_type = row[0], row[1]
        q_col = f'"{col_name.replace(chr(34), chr(34)*2)}"'

        nulls, n_unique = con.execute(
            f"SELECT COUNT(*) - COUNT({q_col}), COUNT(DISTINCT {q_col}) FROM {read_expr}"
        ).fetchone()

        pct_nulls = round((nulls / total_rows) * 100, 2) if total_rows else 0.0
        empty_str = 0
        if "CHAR" in col_type.upper() or "VARCHAR" in col_type.upper() or "TEXT" in col_type.upper():
            empty_str = con.execute(
                f"SELECT COUNT(*) FROM {read_expr} WHERE {q_col} IS NOT NULL AND TRIM(CAST({q_col} AS VARCHAR)) = ''"
            ).fetchone()[0]

        col_info = {
            "columna": col_name,
            "dtype": col_type,
            "nulos": int(nulls),
            "pct_nulos": pct_nulls,
            "vacios_str": int(empty_str),
            "unicos": int(n_unique),
            "pct_unicidad": round((n_unique / total_rows) * 100, 2) if total_rows else 0.0,
            "posible_pk": bool(total_rows > 0 and nulls == 0 and empty_str == 0 and n_unique == total_rows),
            "constante": bool(n_unique <= 1),
        }

        if pct_nulls > NULL_ALERT_THRESHOLD:
            report["alertas"].append(f"NULOS ALTO [{col_name}]: {pct_nulls}% nulos.")
        if empty_str > 0:
            report["alertas"].append(f"STRINGS VACIOS [{col_name}]: {empty_str:,} valores vacíos o espacios.")
        if col_info["constante"] and total_rows > 0:
            report["alertas"].append(f"CONSTANTE [{col_name}]: tiene {n_unique} valor único.")

        report["detalle_columnas"].append(col_info)

    con.close()
    return report


# ---------------------------------------------------------------------------
# Render: Consola y Markdown
# ---------------------------------------------------------------------------
def build_markdown(report: dict) -> str:
    pks = [c["columna"] for c in report["detalle_columnas"] if c["posible_pk"]]
    mem = f"{report['memoria_mb']} MB" if report["memoria_mb"] is not None else "N/A (DuckDB)"

    lines = [
        f"# Data Profiling — `{report['fuente']}`",
        "",
        f"- **Generado:** {report['generado_en']}",
        f"- **Motor:** `{report['motor']}`",
        f"- **Filas:** {report['filas']:,}",
        f"- **Columnas:** {report['columnas']}",
        f"- **Memoria:** {mem}",
        f"- **Duplicados exactos:** {report['duplicados_exactos']:,} ({report['pct_duplicados']}%)",
        f"- **Posibles PKs individuales:** {', '.join(pks) if pks else 'Ninguna'}",
        "",
        "## Alertas automáticas",
    ]

    if report["alertas"]:
        lines.extend([f"- {a}" for a in report["alertas"]])
    else:
        lines.append("- Sin alertas críticas detectadas.")

    lines.extend([
        "",
        "## Detalle por columna",
        "| Columna | Tipo | % Nulos | Vacíos str | Únicos | % Unicidad | PK? | Constante? |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :---: | :---: |",
    ])

    for c in report["detalle_columnas"]:
        lines.append(
            f"| `{c['columna']}` | `{c['dtype']}` | {c['pct_nulos']}% | {c['vacios_str']:,} "
            f"| {c['unicos']:,} | {c['pct_unicidad']}% | {'Sí' if c['posible_pk'] else 'No'} "
            f"| {'Sí' if c['constante'] else 'No'} |"
        )

    return "\n".join(lines) + "\n"


def print_console_summary(report: dict) -> None:
    print(f"\n=== PERITAJE: {report['fuente']} ({report['motor']}) ===")
    print(
        f"Filas: {report['filas']:,} | Columnas: {report['columnas']} | "
        f"Duplicados: {report['duplicados_exactos']:,} ({report['pct_duplicados']}%)"
    )

    if report["alertas"]:
        print("\n--- Alertas ---")
        for a in report["alertas"]:
            print(f"  [!] {a}")
    else:
        print("\n--- Alertas: Ninguna ---")

    pks = [c["columna"] for c in report["detalle_columnas"] if c["posible_pk"]]
    print(f"\nPosibles PKs: {pks if pks else 'Ninguna'}")


def main() -> None:
    args = parse_args()
    path = Path(args.target)

    if args.duckdb:
        report = profile_with_duckdb(args.target, sep=args.sep)
    else:
        df = load_local_pandas(args.target, sep=args.sep, encoding=args.encoding, limit=args.limit)
        report = profile_dataframe(df, path.name)

    print_console_summary(report)

    base_dir = Path(args.out_dir) if args.out_dir else path.parent
    base_dir.mkdir(parents=True, exist_ok=True)
    out_base = base_dir / path.stem

    json_path = out_base.with_suffix(".profiling.json")
    md_path = out_base.with_suffix(".profiling.md")

    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(build_markdown(report), encoding="utf-8")

    print(f"\nReportes generados:\n  - {json_path}\n  - {md_path}")


if __name__ == "__main__":
    main()