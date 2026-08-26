"""Dependency-free ASCII grid exporter for fake super-resolution outputs."""

from __future__ import annotations

from dataclasses import dataclass

from dtm_sr.application.ports import ModelOutput, ModelOutputExportResult

DEFAULT_FAKE_OUTPUT_FILENAME = "fabdem_sr_10m_fake.asc"
DEFAULT_FAKE_OUTPUT_CONTENT_TYPE = "text/plain; format=aaigrid; charset=utf-8"


@dataclass(frozen=True, slots=True)
class AsciiGridOutputExportOptions:
    """Options used by the temporary fake output raster exporter."""

    filename: str = DEFAULT_FAKE_OUTPUT_FILENAME
    content_type: str = DEFAULT_FAKE_OUTPUT_CONTENT_TYPE
    nodata_value: float = -9999.0


class AsciiGridModelOutputExporter:
    """Export single-band model outputs as valid Esri ASCII Grid bytes.

    This temporary exporter is intentionally dependency-free. It produces a
    raster format that GDAL/Rasterio can open when geospatial libraries are
    installed, while keeping CI independent from native geospatial packages.
    """

    def __init__(self, options: AsciiGridOutputExportOptions | None = None) -> None:
        self._options = options or AsciiGridOutputExportOptions()

    def export(
        self,
        output: ModelOutput,
        *,
        filename: str | None = None,
    ) -> ModelOutputExportResult:
        """Serialize a model output to an ASCII Grid raster artifact."""
        grid = output.target_grid
        xllcorner = grid.transform[2]
        yllcorner = grid.transform[5] + (grid.transform[4] * grid.height)
        cellsize = grid.resolution[0]
        resolved_filename = filename or self._options.filename

        lines = [
            f"ncols {grid.width}",
            f"nrows {grid.height}",
            f"xllcorner {_format_number(xllcorner)}",
            f"yllcorner {_format_number(yllcorner)}",
            f"cellsize {_format_number(cellsize)}",
            f"NODATA_value {_format_number(self._options.nodata_value)}",
        ]
        lines.extend(" ".join(_format_number(value) for value in row) for row in output.values)
        content = ("\n".join(lines) + "\n").encode("utf-8")
        return ModelOutputExportResult(
            content=content,
            filename=resolved_filename,
            content_type=self._options.content_type,
            metadata={
                "driver": "AAIGrid",
                "crs": grid.crs,
                "width": grid.width,
                "height": grid.height,
                "cellsize": cellsize,
                "model_id": output.model_id,
                "model_version": output.model_version,
                "source_metadata": dict(output.metadata),
            },
        )


def _format_number(value: float | int) -> str:
    normalized = float(value)
    if normalized.is_integer():
        return str(int(normalized))
    return f"{normalized:.10g}"


__all__ = [
    "AsciiGridModelOutputExporter",
    "AsciiGridOutputExportOptions",
    "DEFAULT_FAKE_OUTPUT_CONTENT_TYPE",
    "DEFAULT_FAKE_OUTPUT_FILENAME",
]
