import base64

from mcp import Client

from adopt_mcp.server import WEBSITE_URL


async def test_server_advertises_adopt_logo(server):
    async with Client(server) as client:
        info = client.server_info
    assert info.title == "Adopt platform"
    assert info.website_url == WEBSITE_URL
    (icon,) = info.icons
    assert icon.mime_type == "image/png" and icon.sizes == ["128x128"]
    head, data = icon.src.split(",", 1)
    assert head == "data:image/png;base64"
    assert base64.b64decode(data).startswith(b"\x89PNG\r\n\x1a\n")
