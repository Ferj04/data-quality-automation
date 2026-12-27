"""Reglas de calidad sobre un CSV. Sale con código 1 si alguna regla falla."""
import sys

import pandas as pd

REQUIRED_COLUMNS = ["order_id", "customer_id", "amount"]
KEY = "order_id"


def run_checks(df: pd.DataFrame) -> list[str]:
    """Devuelve la lista de fallas. Lista vacía significa que todas las reglas pasaron."""
    failures = []

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        failures.append(f"faltan columnas: {missing}")
        return failures  # sin las columnas no tiene sentido seguir

    for col in REQUIRED_COLUMNS:
        nulls = int(df[col].isnull().sum())
        if nulls > 0:
            failures.append(f"{col}: {nulls} valores nulos")

    duplicates = int(df[KEY].duplicated().sum())
    if duplicates > 0:
        failures.append(f"{KEY}: {duplicates} duplicados")

    negatives = int((df["amount"] < 0).sum())
    if negatives > 0:
        failures.append(f"amount: {negatives} montos negativos")

    return failures


def main(path: str) -> int:
    df = pd.read_csv(path)
    failures = run_checks(df)
    if failures:
        print(f"FALLÓ ({len(failures)} reglas):")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print(f"OK: {len(df)} filas pasaron todas las reglas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
