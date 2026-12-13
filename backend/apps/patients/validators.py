"""
CareLink Kerala — Clinical File & Attachment Security Validator
Enforces strict MIME-type, extension, file size, and path-traversal boundaries.
"""
import os
from django.core.exceptions import ValidationError

ALLOWED_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png', '.webp', '.dcm'}
ALLOWED_MIME_TYPES = {
    'application/pdf',
    'image/jpeg',
    'image/png',
    'image/webp',
    'application/dicom'
}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_clinical_attachment(file_obj):
    """
    Validates uploaded clinical files for size, extension, and dangerous payloads.
    """
    if not file_obj:
        raise ValidationError("No file provided.")

    # 1. Size Check
    if file_obj.size > MAX_FILE_SIZE_BYTES:
        raise ValidationError(f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB.")

    # 2. Extension Check
    name = file_obj.name or ''
    _, ext = os.path.splitext(name)
    ext_lower = ext.lower()

    if '\x00' in name or '/' in name or '\\' in name:
        raise ValidationError("Illegal characters in filename.")

    if ext_lower not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"File extension '{ext_lower}' is not permitted for clinical document storage.")

    # 3. Content-Type (MIME) Check
    content_type = getattr(file_obj, 'content_type', '')
    if content_type and content_type.lower() not in ALLOWED_MIME_TYPES:
        raise ValidationError(f"File MIME type '{content_type}' is not recognized as a safe clinical document.")

    return True
