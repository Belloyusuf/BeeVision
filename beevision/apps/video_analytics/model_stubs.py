"""
BeeVision — Analytics model stubs for development and testing.

Defines the initial set of analytics model registrations.
Called by the data migration to seed the model registry.

Each stub is clearly labelled as MOCK or STUB until real model
weights, evaluation metrics, and hardware benchmarks are available.

No biometric models are defined here. Any such model requires
independent legal authorization before it can be registered.
"""

import logging

logger = logging.getLogger("beevision.video_analytics.stubs")

# ---------------------------------------------------------------------------
# Initial model definitions
# ---------------------------------------------------------------------------

INITIAL_MODELS = [
    {
        "identifier":    "bv-motion-detect-v1",
        "version":       "1.0.0",
        "task_type":     "motion",
        "description":   (
            "STUB — Motion detection using frame differencing. "
            "Replace with real model weights before production deployment. "
            "Evaluation metrics not yet validated."
        ),
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  False,
        "config_schema": {
            "type": "object",
            "properties": {
                "sensitivity": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.5},
                "min_area_px": {"type": "integer", "minimum": 0, "default": 500},
            },
        },
    },
    {
        "identifier":    "bv-person-detect-v1",
        "version":       "1.0.0",
        "task_type":     "person",
        "description":   (
            "STUB — Person detection (bounding box only). "
            "Does NOT perform identity recognition. "
            "Replace with validated model weights before production."
        ),
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  True,
        "config_schema": {
            "type": "object",
            "properties": {
                "min_height_px": {"type": "integer", "minimum": 0, "default": 50},
            },
        },
    },
    {
        "identifier":    "bv-vehicle-detect-v1",
        "version":       "1.0.0",
        "task_type":     "vehicle",
        "description":   (
            "STUB — Vehicle detection (bounding box, no plate recognition). "
            "Replace with validated model before production."
        ),
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  True,
        "config_schema": {
            "type": "object",
            "properties": {
                "vehicle_types": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["car", "truck", "bus", "motorcycle", "bicycle"]},
                    "default": ["car", "truck", "bus"],
                },
            },
        },
    },
    {
        "identifier":    "bv-vehicle-classify-v1",
        "version":       "1.0.0",
        "task_type":     "vehicle_class",
        "description":   "STUB — Vehicle type classification. No plate reading.",
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  True,
        "config_schema": {},
    },
    {
        "identifier":    "bv-intrusion-detect-v1",
        "version":       "1.0.0",
        "task_type":     "intrusion",
        "description":   (
            "STUB — Restricted area intrusion detection. "
            "Requires zone polygons in configuration."
        ),
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  True,
        "config_schema": {
            "type": "object",
            "properties": {
                "zones": {
                    "type": "array",
                    "description": "List of polygon zone definitions [[x,y],...] in % coordinates",
                    "items": {
                        "type": "object",
                        "properties": {
                            "zone_id": {"type": "string"},
                            "points": {"type": "array"},
                        },
                    },
                },
            },
        },
    },
    {
        "identifier":    "bv-line-crossing-v1",
        "version":       "1.0.0",
        "task_type":     "line_crossing",
        "description":   "STUB — Virtual line crossing detection. Requires line definition.",
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  True,
        "config_schema": {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "line_id": {"type": "string"},
                            "start":   {"type": "array"},
                            "end":     {"type": "array"},
                            "direction": {"type": "string", "enum": ["both", "in", "out"]},
                        },
                    },
                },
            },
        },
    },
    {
        "identifier":    "bv-crowd-density-v1",
        "version":       "1.0.0",
        "task_type":     "crowd_density",
        "description":   "STUB — Crowd density estimation. Reports count estimates, not individual tracking.",
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  True,
        "config_schema": {
            "type": "object",
            "properties": {
                "density_threshold": {"type": "integer", "minimum": 1, "default": 20},
            },
        },
    },
    {
        "identifier":    "bv-tampering-detect-v1",
        "version":       "1.0.0",
        "task_type":     "tampering",
        "description":   "STUB — Camera tampering detection (blocking, defocus, repositioning).",
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  False,
        "config_schema": {},
    },
    {
        "identifier":    "bv-scene-change-v1",
        "version":       "1.0.0",
        "task_type":     "scene_change",
        "description":   "STUB — Significant scene change detection (lighting, obstruction).",
        "evaluation_metrics": {},
        "artifact_uri":  "",
        "requires_gpu":  False,
        "config_schema": {
            "type": "object",
            "properties": {
                "sensitivity": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.7},
            },
        },
    },
]


def seed_model_registry() -> int:
    """
    Seed the analytics model registry with initial stubs.
    Idempotent — safe to call multiple times.
    Returns number of new registrations created.
    """
    from beevision.apps.video_analytics.services import register_model

    created = 0
    for defn in INITIAL_MODELS:
        _, was_created = __import__("beevision.apps.video_analytics.models",
                                    fromlist=["AnalyticsModel"]
                                    ).AnalyticsModel.objects.get_or_create(
            identifier=defn["identifier"],
            version=defn["version"],
            defaults={
                "task_type":          defn["task_type"],
                "description":        defn["description"],
                "evaluation_metrics": defn["evaluation_metrics"],
                "artifact_uri":       defn["artifact_uri"],
                "requires_gpu":       defn["requires_gpu"],
                "config_schema":      defn["config_schema"],
                "deployment_status":  "registered",
            },
        )
        if was_created:
            created += 1

    logger.info(f"Model registry seeded: {created} new, {len(INITIAL_MODELS) - created} existing")
    return created
