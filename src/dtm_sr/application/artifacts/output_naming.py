"""Naming rules for final super-resolution raster artifacts."""

from pathlib import Path

DEFAULT_SR_OUTPUT_ARTIFACT_TYPE = "mdt_sr_10m"
DEFAULT_SR_OUTPUT_FILENAME = "mdt_sr_10m.tif"
DEFAULT_SR_METADATA_FILENAME = "mdt_sr_10m_metadata.json"
DEFAULT_SR_QA_REPORT_FILENAME = "mdt_sr_10m_qa_report.json"


def build_sr_output_filename(input_filename: str) -> str:
    """Build the final SR filename from the original input raster filename."""
    source_name = Path(input_filename).name.strip()
    stem = Path(source_name).stem.strip(" .")

    if not stem:
        return DEFAULT_SR_OUTPUT_FILENAME

    return f"{stem}_sr_10m.tif"


def build_sr_report_filenames(input_filename: str) -> tuple[str, str]:
    """Build metadata and QA report filenames from the original input name."""
    output_stem = Path(build_sr_output_filename(input_filename)).stem
    return (
        f"{output_stem}_metadata.json",
        f"{output_stem}_qa_report.json",
    )
