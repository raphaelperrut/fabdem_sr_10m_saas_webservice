"""Bounded spatial diagnostics, used only by the standalone surface comparison."""

from __future__ import annotations

import heapq
import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.windows import Window

Array = npt.NDArray[np.float64]
Mask = npt.NDArray[np.bool_]
ABS_THRESHOLDS = (0.1, 0.5, 1, 2, 5, 10, 20, 50, 100, 500, 1000)
NEG_THRESHOLDS = (1, 2, 5, 10, 20, 50, 100, 500, 1000)
POS_THRESHOLDS = (1, 2, 5, 10, 20, 50, 100)
HIST_EDGES = (-100, -50, -20, -10, -5, -2, -1, -0.5, -0.1, 0.1, 0.5, 1, 2, 5, 10, 20, 50, 100)
CLASS_LEGEND = {
    "0": "-1 <= delta <= 1",
    "1": "-2 <= delta < -1",
    "2": "-5 <= delta < -2",
    "3": "-10 <= delta < -5",
    "4": "-20 <= delta < -10",
    "5": "-50 <= delta < -20",
    "6": "delta < -50",
    "7": "1 < delta <= 2",
    "8": "2 < delta <= 5",
    "9": "5 < delta <= 10",
    "10": "10 < delta <= 20",
    "11": "20 < delta <= 50",
    "12": "delta > 50",
    "255": "nodata",
}
CATEGORIES = ("most_negative", "most_positive", "largest_absolute")


def outlier_classes(delta: Array, valid: Mask) -> npt.NDArray[np.uint8]:
    """Disjoint intervals: the outer magnitude boundary belongs to the lower class."""
    result = np.full(delta.shape, 255, dtype=np.uint8)
    result[valid] = 0
    for positive, offset in ((False, 0), (True, 6)):
        selected = valid & ((delta > 1) if positive else (delta < -1))
        result[selected] = (
            np.searchsorted([2, 5, 10, 20, 50], np.abs(delta[selected]), side="left") + 1 + offset
        ).astype(np.uint8)
    return result


def _counts(values: Array, thresholds: tuple[float, ...], sign: int = 0) -> list[int]:
    data = np.abs(values) if sign == 0 else values * sign
    return [int(np.count_nonzero(data > t)) for t in thresholds]


def _table(counts: list[int], thresholds: tuple[float, ...], total: int) -> list[dict[str, Any]]:
    return [
        {"threshold_m": t, "count": n, "percent": 100.0 * n / total}
        for t, n in zip(thresholds, counts, strict=True)
    ]


class SpatialStatistics:
    """Exact counters and three bounded heaps; ties resolve by ascending row/column."""

    def __init__(self, count: int, transform: Any) -> None:
        self.count = count
        self.transform = transform
        self.heaps: dict[str, list[Any]] = {category: [] for category in CATEGORIES}
        self.globals: dict[str, dict[str, Any]] = {}
        self.absolute = [0] * len(ABS_THRESHOLDS)
        self.negative = [0] * len(NEG_THRESHOLDS)
        self.positive = [0] * len(POS_THRESHOLDS)
        self.histogram = np.zeros(len(HIST_EDGES) + 1, dtype=np.int64)
        self.blocks = 0
        self.empty_blocks = 0

    def point(self, row: int, col: int, sr: float, baseline: float) -> dict[str, Any]:
        x, y = self.transform * (col + 0.5, row + 0.5)
        return {
            "pixel_id": f"{row}:{col}",
            "row": row,
            "column": col,
            "x": x,
            "y": y,
            "sr_value": sr,
            "baseline_value": baseline,
            "delta": sr - baseline,
            "abs_delta": abs(sr - baseline),
        }

    def update(self, sr: Array, baseline: Array, valid: Mask, window: Window) -> dict[str, Any]:
        """Inspect a window, returning aggregate properties for immediate streaming."""
        indices = np.flatnonzero(valid)
        left, right = sr.ravel()[indices], baseline.ravel()[indices]
        values = left - right
        size = int(values.size)
        self.blocks += 1
        props: dict[str, Any] = {
            "row": int(window.row_off),
            "column": int(window.col_off),
            "width": int(window.width),
            "height": int(window.height),
            "valid_count": size,
            "mean_delta": None,
            "mean_abs_delta": None,
            "rmse_difference": None,
            "max_abs_delta": None,
            **{f"pct_abs_gt_{t}": None for t in (1, 2, 5, 10, 20, 50)},
        }
        if not size:
            self.empty_blocks += 1
            return props
        absolute = np.abs(values)
        for accumulator, thresholds, sign in (
            (self.absolute, ABS_THRESHOLDS, 0),
            (self.negative, NEG_THRESHOLDS, -1),
            (self.positive, POS_THRESHOLDS, 1),
        ):
            counts = _counts(values, thresholds, sign)
            for i, n in enumerate(counts):
                accumulator[i] += n
        # Bins are [-inf,-100), [-100,-50), ..., [100,+inf).
        bins = np.searchsorted(HIST_EDGES, values, side="right")
        self.histogram += np.bincount(bins, minlength=len(HIST_EDGES) + 1)
        props.update(
            mean_delta=float(values.mean()),
            mean_abs_delta=float(absolute.mean()),
            rmse_difference=float(np.sqrt(np.mean(values**2))),
            max_abs_delta=float(absolute.max()),
        )
        props.update(
            {
                f"pct_abs_gt_{t}": 100.0 * int(np.count_nonzero(absolute > t)) / size
                for t in (1, 2, 5, 10, 20, 50)
            }
        )

        def point_at(i: int) -> dict[str, Any]:
            row, col = divmod(int(indices[i]), int(window.width))
            return self.point(
                row + int(window.row_off),
                col + int(window.col_off),
                float(left[i]),
                float(right[i]),
            )

        for name, score in (
            ("minimum", -values),
            ("maximum", values),
            ("largest_absolute", absolute),
        ):
            i = int(np.argmax(score))
            point = point_at(i)
            old = self.globals.get(name)
            old_score = (
                None
                if old is None
                else (
                    -old["delta"]
                    if name == "minimum"
                    else old["abs_delta" if name == "largest_absolute" else "delta"]
                )
            )
            key = (float(score[i]), -point["row"], -point["column"])
            if old is None or key > (old_score, -old["row"], -old["column"]):
                self.globals[name] = point

        for category, score in (
            ("most_negative", -values),
            ("most_positive", values),
            ("largest_absolute", absolute),
        ):
            heap = self.heaps[category]
            eligible = np.ones(size, dtype=bool) if category == "largest_absolute" else score > 0
            if len(heap) == self.count:
                eligible &= score >= heap[0][0]
            candidates = np.flatnonzero(eligible)
            if candidates.size > self.count:
                cutoff = np.partition(score[candidates], -self.count)[-self.count]
                better = candidates[score[candidates] > cutoff]
                tied = candidates[score[candidates] == cutoff][: self.count - len(better)]
                candidates = np.concatenate((better, tied))
            for candidate in candidates:
                i = int(candidate)
                point = point_at(i)
                entry = (float(score[i]), -point["row"], -point["column"], point)
                if len(heap) < self.count:
                    heapq.heappush(heap, entry)
                elif entry[:3] > heap[0][:3]:
                    heapq.heapreplace(heap, entry)
        return props

    def report(self, total: int) -> dict[str, Any]:
        points: dict[str, dict[str, Any]] = {}
        rankings: dict[str, list[str]] = {}
        for category, heap in self.heaps.items():
            rankings[category] = []
            for rank, entry in enumerate(sorted(heap, reverse=True), 1):
                point = entry[3]
                key = point["pixel_id"]
                rankings[category].append(key)
                if key not in points:
                    points[key] = {**point, "category": category, "rank": rank, "memberships": []}
                points[key]["memberships"].append({"category": category, "rank": rank})
        histogram = []
        bounds = (None, *HIST_EDGES, None)
        for i, count in enumerate(self.histogram):
            histogram.append(
                {
                    "lower_inclusive": bounds[i],
                    "upper_exclusive": bounds[i + 1],
                    "count": int(count),
                    "percent": 100.0 * int(count) / total,
                }
            )
        return {
            "extended_thresholds": {
                "operator": "abs(delta) > threshold_m",
                "exact": True,
                "values": _table(self.absolute, ABS_THRESHOLDS, total),
            },
            "signed_thresholds": {
                "exact": True,
                "negative_operator": "delta < -threshold_m",
                "positive_operator": "delta > threshold_m",
                "negative": _table(self.negative, NEG_THRESHOLDS, total),
                "positive": _table(self.positive, POS_THRESHOLDS, total),
            },
            "histogram": {
                "exact": True,
                "intervals": "[lower, upper); null = unbounded",
                "bins": histogram,
            },
            "global_extremes": self.globals,
            "top_extremes": {
                "exact": True,
                "requested_count": self.count,
                "tie_break": "row ascending, column ascending",
                "sign_policy": "negative < 0; positive > 0; absolute includes zero",
                "rankings": rankings,
                "unique_points": list(points.values()),
            },
            "outlier_classes": CLASS_LEGEND,
            "spatial_block_summary": {
                "block_count": self.blocks,
                "empty_blocks": self.empty_blocks,
                "statistics": "exact within each window; empty = null",
            },
        }


def _local_stats(values: Array) -> dict[str, Any]:
    return {
        "min": float(values.min()),
        "max": float(values.max()),
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "std": float(values.std()),
    }


def extreme_neighborhoods(
    sr: Any,
    baseline: Any,
    extremes: dict[str, Any],
    radius: int,
    threshold: float,
    read: Callable[[Any, Window], tuple[Array, Mask]],
    block_size: int,
) -> list[dict[str, Any]]:
    """At most three unique neighborhoods; rereads remain bounded by block_size."""
    result = []
    seen: set[str] = set()
    for center in extremes.values():
        if center["pixel_id"] in seen:
            continue
        seen.add(center["pixel_id"])
        row, col = center["row"], center["column"]
        r0, r1 = max(0, row - radius), min(sr.height, row + radius + 1)
        c0, c1 = max(0, col - radius), min(sr.width, col + radius + 1)
        shape = (r1 - r0, c1 - c0)
        left, right = np.empty(shape), np.empty(shape)
        lv, rv = np.empty(shape, dtype=bool), np.empty(shape, dtype=bool)
        for r in range(r0, r1, block_size):
            for c in range(c0, c1, block_size):
                h, w = min(block_size, r1 - r), min(block_size, c1 - c)
                section = np.s_[r - r0 : r - r0 + h, c - c0 : c - c0 + w]
                left[section], lv[section] = read(sr, Window(c, r, w, h))
                right[section], rv[section] = read(baseline, Window(c, r, w, h))
        valid = lv & rv
        delta = np.zeros(shape)
        delta[valid] = left[valid] - right[valid]
        exceed = valid & (np.abs(delta) > threshold)
        n = int(valid.sum())
        center_exceeds = center["abs_delta"] > threshold
        neighbors = n - 1
        above = int(exceed.sum()) - int(center_exceeds)
        fraction = above / neighbors if neighbors else None
        if not center_exceeds:
            classification = "below_threshold"
        elif not neighbors:
            classification = "insufficient_neighbors"
        elif above == 0:
            classification = "isolated"
        elif fraction is not None and fraction >= 0.5:
            classification = "strongly_clustered"
        else:
            classification = "locally_clustered"

        def matrix(values: Array, mask: Mask) -> list[list[float | None]]:
            return [
                [float(v) if ok else None for v, ok in zip(a, b, strict=True)]
                for a, b in zip(values, mask, strict=True)
            ]

        result.append(
            {
                "center": center,
                "radius_pixels": radius,
                "row_start": r0,
                "column_start": c0,
                "height": shape[0],
                "width": shape[1],
                "valid_count": n,
                "sr_invalid_count": int((~lv).sum()),
                "baseline_invalid_count": int((~rv).sum()),
                "common_invalid_count": int((~valid).sum()),
                "clipped_by_grid_edge": shape != (2 * radius + 1, 2 * radius + 1),
                "distance_to_grid_edge_pixels": min(
                    row, col, sr.height - 1 - row, sr.width - 1 - col
                ),
                "center_sr_near_zero": abs(center["sr_value"]) <= 0.1,
                "near_zero_tolerance_m": 0.1,
                "sr_local": _local_stats(left[valid]),
                "baseline_local": _local_stats(right[valid]),
                "delta_local": _local_stats(delta[valid]),
                "classification": classification,
                "threshold_m": threshold,
                "exceeding_count_including_center": int(exceed.sum()),
                "valid_neighbor_count_excluding_center": neighbors,
                "exceeding_neighbors_excluding_center": above,
                "fraction_exceeding_neighbors": fraction,
                "sr_values": matrix(left, lv),
                "baseline_values": matrix(right, rv),
                "delta_values": matrix(delta, valid),
                "statistics_mask": "common validity; matrices use each input's validity",
            }
        )
    return result


def native_block_feature(sr: Any, window: Window, props: dict[str, Any]) -> dict[str, Any]:
    """Shared native-CRS polygon encoding for aggregate diagnostic blocks."""
    c, r, w, h = window.col_off, window.row_off, window.width, window.height
    ring = [sr.transform * p for p in ((c, r), (c + w, r), (c + w, r + h), (c, r + h), (c, r))]
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": props,
    }


class SpatialProducts:
    """Write windows and vector features immediately; no block list in memory."""

    def __init__(self, folder: Path, sr: Any, delta: bool, classes: bool, stack: ExitStack) -> None:
        self.folder, self.sr = folder, sr
        self.crs = {"type": "name", "properties": {"name": sr.crs.to_string()}}
        self.blocks = stack.enter_context(
            (folder / "delta_blocks.geojson").open("x", encoding="utf-8")
        )
        self.blocks.write(
            '{"type":"FeatureCollection","crs":' + json.dumps(self.crs) + ',"features":['
        )
        self.first = True
        profile = {
            "driver": "GTiff",
            "width": sr.width,
            "height": sr.height,
            "count": 1,
            "crs": sr.crs,
            "transform": sr.transform,
            "tiled": True,
            "blockxsize": 512,
            "blockysize": 512,
            "compress": "DEFLATE",
            "BIGTIFF": "IF_SAFER",
        }
        self.delta = (
            stack.enter_context(
                rasterio.open(
                    folder / "sr_minus_baseline.tif",
                    "w",
                    **profile,
                    dtype="float32",
                    nodata=float("nan"),
                    predictor=3,
                )
            )
            if delta
            else None
        )
        self.classes = (
            stack.enter_context(
                rasterio.open(
                    folder / "delta_outlier_classes.tif",
                    "w",
                    **profile,
                    dtype="uint8",
                    nodata=255,
                    predictor=2,
                )
            )
            if classes
            else None
        )
        for dataset in (self.delta, self.classes):
            if dataset is not None:
                dataset.update_tags(
                    AREA_OR_POINT=sr.tags().get("AREA_OR_POINT", "Area"),
                    resampling="none",
                    definition="SR - external_baseline",
                )
        if self.classes is not None:
            self.classes.update_tags(class_legend=json.dumps(CLASS_LEGEND))

    def update(self, window: Window, delta: Array, valid: Mask, props: dict[str, Any]) -> None:
        feature = native_block_feature(self.sr, window, props)
        self.blocks.write(("" if self.first else ",") + json.dumps(feature, allow_nan=False))
        self.first = False
        if self.delta is not None:
            if np.any(np.abs(delta[valid]) > np.finfo(np.float32).max):
                raise ValueError("Valid delta cannot be represented as float32.")
            output = np.full(delta.shape, np.nan, dtype=np.float32)
            output[valid] = delta[valid].astype(np.float32)
            self.delta.write(output, 1, window=window)
        if self.classes is not None:
            self.classes.write(outlier_classes(delta, valid), 1, window=window)

    def finish(self, points: list[dict[str, Any]]) -> None:
        self.blocks.write("]}\n")
        features = [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [p["x"], p["y"]]},
                "properties": p,
            }
            for p in points
        ]
        with (self.folder / "extreme_points.geojson").open("x", encoding="utf-8") as stream:
            json.dump(
                {"type": "FeatureCollection", "crs": self.crs, "features": features},
                stream,
                allow_nan=False,
            )


@contextmanager
def spatial_products(
    output_dir: Path | None, sr: Any, delta: bool, classes: bool
) -> Iterator[SpatialProducts | None]:
    """Stage outputs; an unsuccessful comparison leaves no partial spatial products."""
    if output_dir is None:
        yield None
        return
    names = ["extreme_points.geojson", "delta_blocks.geojson"]
    if delta:
        names.append("sr_minus_baseline.tif")
    if classes:
        names.append("delta_outlier_classes.tif")
    for name in [*names, "diagnosis.json", "diagnosis.md"]:
        if (output_dir / name).exists():
            raise ValueError(f"Output already exists: {output_dir / name}; choose a new directory.")
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".sr-diagnostic-", dir=output_dir) as temp:
        folder = Path(temp)
        with ExitStack() as stack:
            product = SpatialProducts(folder, sr, delta, classes, stack)
            yield product
        for name in names:
            # Exclusive creation refuses existing paths, including input aliases.
            # Hard links publish without copying a multi-GB raster on the same filesystem.
            (output_dir / name).hardlink_to(folder / name)


def spatial_markdown(report: dict[str, Any]) -> list[str]:
    """Readable spatial summary; full neighbor matrices/rankings remain in JSON."""
    lines = [
        "",
        "## Diagnóstico espacial",
        "",
        "Contagens, histogramas, extremos e estatísticas locais são exatos em float64.",
        "Top-N usa heaps limitados, com desempate por linha/coluna; não usa amostragem.",
        "",
    ]
    for title, rows in (
        ("abs(delta) > limiar", report["extended_thresholds"]["values"]),
        ("delta < -limiar", report["signed_thresholds"]["negative"]),
        ("delta > +limiar", report["signed_thresholds"]["positive"]),
    ):
        lines += [
            f"### {title}",
            "",
            "| Limiar (m) | Contagem | Percentual |",
            "| --- | ---: | ---: |",
        ]
        lines += [f"| {v['threshold_m']} | {v['count']} | {v['percent']} |" for v in rows]
        lines.append("")
    lines += [
        "### Histograma",
        "",
        "Intervalos [inferior, superior); None indica extremo ilimitado.",
        "",
        "| Inferior | Superior | Contagem | Percentual |",
        "| --- | --- | ---: | ---: |",
    ]
    lines += [
        f"| {v['lower_inclusive']} | {v['upper_exclusive']} | {v['count']} | {v['percent']} |"
        for v in report["histogram"]["bins"]
    ]
    lines += [
        "",
        "### Extremos globais",
        "",
        "| Extremo | Linha | Coluna | X | Y | SR | Baseline | Delta |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {key} | "
        + " | ".join(
            str(p[k]) for k in ("row", "column", "x", "y", "sr_value", "baseline_value", "delta")
        )
        + " |"
        for key, p in report["global_extremes"].items()
    ]
    lines += ["", "### Vizinhanças", "", report["local_classification_policy"], ""]
    for n in report["extreme_neighborhoods"]:
        lines += [
            f"Pixel {n['center']['pixel_id']}: **{n['classification']}**; "
            f"vizinhos acima do limiar: {n['exceeding_neighbors_excluding_center']}/"
            f"{n['valid_neighbor_count_excluding_center']}; "
            f"inválidos na interseção: {n['common_invalid_count']}.",
            "",
            "| Superfície local | Min | Max | Média | Mediana | Std |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for key in ("sr_local", "baseline_local", "delta_local"):
            lines.append(
                f"| {key} | "
                + " | ".join(str(n[key][k]) for k in ("min", "max", "mean", "median", "std"))
                + " |"
            )
        lines.append("")
    lines += ["### Classes do raster", "", "| Classe | Intervalo |", "| --- | --- |"]
    lines += [f"| {key} | {value} |" for key, value in CLASS_LEGEND.items()]
    lines += [
        "",
        "### Produtos espaciais",
        "",
        *[f"- {p}" for p in report["generated_spatial_products"]],
        "",
        "GeoJSON no CRS nativo, com membro crs (formato legado para QGIS, não RFC 7946).",
        "Cada ponto é único; memberships contém todas as categorias e ranks.",
        f"Blocos: {report['spatial_block_summary']['block_count']}; "
        "estatísticas agregadas por janela, não valores por pixel.",
        "",
    ]
    return lines
