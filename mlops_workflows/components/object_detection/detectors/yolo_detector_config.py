"""Define the settings of the YOLO detector, without loading any model.

This module imports only Pydantic, so the Pipeline API can validate a
detector configuration without importing ONNX Runtime or OpenCV.
"""

from pydantic import BaseModel, ConfigDict, Field


class YoloDetectorConfig(BaseModel):
    """Define the settings used by the YOLO detector.

    Strict and closed: a misspelled field (``confidence_treshold``) is
    refused instead of silently falling back to the default.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    model_path: str = Field(min_length=1)
    class_names: list[str] | None = Field(default=None, min_length=1)
    confidence_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    iou_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
