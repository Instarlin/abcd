"""ML service package."""

from .run_inference import run_inference_from_path  # re-export for convenience

__all__ = ["run_inference_from_path"]
