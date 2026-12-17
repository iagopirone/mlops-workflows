"""Name the artifact reference types with plain text tags.

The tags let pipeline definitions and stored references say which kind of
artifact they mean without importing the reference classes, some of which
import OpenCV. ``reference_serialization`` maps each tag to its class.
"""

from typing import Literal

ReferenceType = Literal[
    "image", "video", "detection", "text", "class_count", "execution_report"
]
