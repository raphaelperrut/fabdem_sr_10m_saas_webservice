"""Raster infrastructure adapters."""

from dtm_sr.infrastructure.raster.aoi_transform import (
    DEFAULT_TRANSFORM_BOUNDS_DENSIFY_POINTS,
    STAC_WGS84_CRS,
    RasterioAoiToWgs84Transformer,
    transform_aoi_to_wgs84,
)
from dtm_sr.infrastructure.raster.ascii_grid_output_exporter import (
    AsciiGridModelOutputExporter,
    AsciiGridOutputExportOptions,
)
from dtm_sr.infrastructure.raster.chunked_executor import RasterioChunkedRealPipelineExecutor
from dtm_sr.infrastructure.raster.cog_exporter import (
    DEFAULT_COG_NODATA_VALUE,
    DEFAULT_COG_OUTPUT_CONTENT_TYPE,
    DEFAULT_COG_OUTPUT_FILENAME,
    CogExporter,
    CogExportOptions,
)
from dtm_sr.infrastructure.raster.input_stack_geotiff_exporter import (
    DEFAULT_INPUT_STACK_CONTENT_TYPE,
    DEFAULT_INPUT_STACK_FILENAME,
    InputStackGeoTiffExportOptions,
    RasterioInputStackGeoTiffExporter,
    band_tags_for_stack,
    channel_statistics_for_stack,
)
from dtm_sr.infrastructure.raster.rasterio_inspector import RasterioRasterInspector
from dtm_sr.infrastructure.raster.real_input_alignment import (
    AlignedRasterBand,
    FabdemReadResult,
    RasterAlignmentError,
    RasterAlignmentErrorCode,
    RasterAlignmentStep,
    RasterioRealInputStackBuilder,
    RealInputStackResult,
    Sentinel2AlignmentResult,
    align_sentinel2_scene,
    read_fabdem,
)

__all__ = [
    "transform_aoi_to_wgs84",
    "RasterioAoiToWgs84Transformer",
    "STAC_WGS84_CRS",
    "DEFAULT_TRANSFORM_BOUNDS_DENSIFY_POINTS",
    "AsciiGridModelOutputExporter",
    "AsciiGridOutputExportOptions",
    "CogExporter",
    "CogExportOptions",
    "DEFAULT_COG_NODATA_VALUE",
    "DEFAULT_COG_OUTPUT_CONTENT_TYPE",
    "DEFAULT_COG_OUTPUT_FILENAME",
    "RasterioChunkedRealPipelineExecutor",
    "DEFAULT_INPUT_STACK_CONTENT_TYPE",
    "DEFAULT_INPUT_STACK_FILENAME",
    "InputStackGeoTiffExportOptions",
    "RasterioInputStackGeoTiffExporter",
    "RasterioRasterInspector",
    "AlignedRasterBand",
    "FabdemReadResult",
    "RasterAlignmentError",
    "RasterAlignmentErrorCode",
    "RasterAlignmentStep",
    "RasterioRealInputStackBuilder",
    "RealInputStackResult",
    "Sentinel2AlignmentResult",
    "align_sentinel2_scene",
    "read_fabdem",
    "band_tags_for_stack",
    "channel_statistics_for_stack",
]
