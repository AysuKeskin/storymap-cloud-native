import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

import main


def image_bytes(size=(1200, 800), fmt='JPEG', mode='RGB'):
    out = io.BytesIO()
    Image.new(mode, size, 'red').save(out, format=fmt)
    return out.getvalue()


def event(name, content_type='image/jpeg', bucket='media'):
    return SimpleNamespace(data={'bucket': bucket, 'name': name, 'contentType': content_type})


@pytest.mark.parametrize('name,ctype,expected', [
    ('stories/2026/12/a.jpg', 'image/jpeg', True),
    ('stories/a.png', 'image/png', True),
    ('thumbnails/stories/a.jpg', 'image/jpeg', False),
    ('stories/a.mp4', 'video/mp4', False),
    ('', 'image/jpeg', False),
])
def test_should_process(name, ctype, expected):
    assert main.should_process(name, ctype) is expected


def test_thumbnail_fits_in_box_and_keeps_aspect_ratio():
    thumb = main.make_thumbnail(image_bytes((1200, 800)), 'JPEG')
    with Image.open(io.BytesIO(thumb)) as img:
        assert img.size == (400, 267)


def test_small_image_is_not_upscaled():
    thumb = main.make_thumbnail(image_bytes((100, 50), 'PNG'), 'PNG')
    with Image.open(io.BytesIO(thumb)) as img:
        assert img.size == (100, 50)


def test_png_with_alpha_saved_as_png():
    thumb = main.make_thumbnail(image_bytes((800, 800), 'PNG', 'RGBA'), 'PNG')
    with Image.open(io.BytesIO(thumb)) as img:
        assert img.format == 'PNG' and img.size == (400, 400)


def test_handle_writes_thumbnail_next_to_original():
    bucket = MagicMock()
    blobs = {}
    bucket.blob.side_effect = lambda n: blobs.setdefault(n, MagicMock(name=n))
    blobs['stories/a.jpg'] = MagicMock(download_as_bytes=MagicMock(return_value=image_bytes()))
    client = MagicMock(bucket=MagicMock(return_value=bucket))
    with patch('main.get_client', return_value=client):
        main.handle(event('stories/a.jpg'))
    target = blobs['thumbnails/stories/a.jpg']
    target.upload_from_string.assert_called_once()
    assert target.upload_from_string.call_args.kwargs['content_type'] == 'image/jpeg'


def test_handle_skips_own_output():
    with patch('main.get_client') as get_client:
        main.handle(event('thumbnails/stories/a.jpg'))
    get_client.assert_not_called()
