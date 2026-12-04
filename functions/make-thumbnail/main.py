"""
make-thumbnail — Cloud Function (gen2), triggered by `google.cloud.storage.object.v1.finalized`
on the media bucket.

For every uploaded JPEG/PNG it writes a resized copy (max 400x400, aspect ratio
kept) to `thumbnails/<original path>` in the same bucket. Objects already under
`thumbnails/` are skipped, so the function's own output does not trigger it again.
"""
import io
import logging

import functions_framework
from google.cloud import storage
from PIL import Image, ImageOps

THUMB_PREFIX = 'thumbnails/'
THUMB_SIZE = (400, 400)
IMAGE_TYPES = {'image/jpeg': 'JPEG', 'image/png': 'PNG'}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('make-thumbnail')

_client = None


def get_client():
    global _client
    if _client is None:
        _client = storage.Client()
    return _client


def should_process(name, content_type):
    return bool(name) and not name.startswith(THUMB_PREFIX) and content_type in IMAGE_TYPES


def make_thumbnail(data, image_format):
    """Return thumbnail bytes for the given image bytes."""
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)  # respect phone camera rotation
        img.thumbnail(THUMB_SIZE)
        if image_format == 'JPEG' and img.mode not in ('RGB', 'L'):
            img = img.convert('RGB')
        out = io.BytesIO()
        img.save(out, format=image_format, optimize=True, **({'quality': 85} if image_format == 'JPEG' else {}))
        return out.getvalue()


@functions_framework.cloud_event
def handle(cloud_event):
    data = cloud_event.data
    bucket_name, name = data.get('bucket'), data.get('name')
    content_type = data.get('contentType')
    if not should_process(name, content_type):
        logger.info('Skipping %s (%s)', name, content_type)
        return

    bucket = get_client().bucket(bucket_name)
    source = bucket.blob(name)
    thumb = make_thumbnail(source.download_as_bytes(), IMAGE_TYPES[content_type])

    target = bucket.blob(THUMB_PREFIX + name)
    target.cache_control = 'public, max-age=86400'
    target.upload_from_string(thumb, content_type=content_type)
    logger.info('Wrote %s%s (%d bytes)', THUMB_PREFIX, name, len(thumb))
