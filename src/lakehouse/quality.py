"""Lightweight data quality gates. A failed check stops the pipeline before bad data
is published to the next layer."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

log = logging.getLogger(__name__)


class DataQualityError(Exception):
    pass


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


def _not_empty(df: DataFrame) -> CheckResult:
    n = df.limit(1).count()
    return CheckResult("not_empty", n > 0, f"rows>0: {n > 0}")


def _no_nulls(df: DataFrame, cols: list[str]) -> CheckResult:
    exprs = [F.sum(F.col(c).isNull().cast("int")).alias(c) for c in cols]
    nulls = df.agg(*exprs).first().asDict()
    bad = {c: v for c, v in nulls.items() if v}
    return CheckResult("no_nulls", not bad, f"null counts: {bad or 'none'}")


def _unique(df: DataFrame, keys: list[str]) -> CheckResult:
    dupes = df.groupBy(*keys).count().where("count > 1").count()
    return CheckResult("unique_keys", dupes == 0, f"duplicate keys: {dupes}")


def _in_range(df: DataFrame, col: str, lo: float, hi: float) -> CheckResult:
    bad = df.where((F.col(col) < lo) | (F.col(col) > hi)).count()
    return CheckResult(f"range_{col}", bad == 0, f"{bad} rows outside [{lo}, {hi}]")


def check_silver(df: DataFrame) -> list[CheckResult]:
    results = [
        _not_empty(df),
        _no_nulls(df, ["city", "observed_at", "temperature_c"]),
        _unique(df, ["city", "observed_at"]),
        _in_range(df, "temperature_c", -60, 60),
        _in_range(df, "humidity_pct", 0, 100),
        _in_range(df, "precipitation_mm", 0, 500),
    ]
    _raise_on_failure("silver", results)
    return results


def check_gold(df: DataFrame) -> list[CheckResult]:
    results = [
        _not_empty(df),
        _unique(df, ["city", "observed_date"]),
        _in_range(df, "hours_observed", 1, 24),
    ]
    _raise_on_failure("gold", results)
    return results


def _raise_on_failure(layer: str, results: list[CheckResult]) -> None:
    for r in results:
        log.info("[DQ %s] %-22s %s  %s", layer, r.name, "PASS" if r.passed else "FAIL", r.detail)
    failed = [r for r in results if not r.passed]
    if failed:
        raise DataQualityError(f"{layer}: {', '.join(f'{r.name} ({r.detail})' for r in failed)}")
