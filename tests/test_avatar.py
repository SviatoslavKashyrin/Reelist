import io

from httpx import AsyncClient
from PIL import Image

URL = "/api/v1/users/me/avatar"


def picture(size: tuple[int, int] = (600, 300), kind: str = "JPEG") -> bytes:
    image = Image.new("RGB", size, "red")
    exif = Image.Exif()
    exif[0x010F] = "Secret camera"
    data = io.BytesIO()
    image.save(data, kind, exif=exif)
    return data.getvalue()


async def test_upload_replace_and_remove(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    assert (await client.put(URL, files={"file": picture()})).status_code == 401
    urls = []
    for kind in ("PNG", "JPEG"):
        file = {"file": picture(kind=kind)}
        resp = await client.put(URL, files=file, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        urls.append(resp.json()["avatar_url"])
    assert (await client.get(urls[0])).status_code == 404  # replaced

    resp = await client.get(urls[1])
    assert resp.headers["content-type"] == "image/webp"
    assert b"Secret" not in resp.content
    assert Image.open(io.BytesIO(resp.content)).size == (320, 320)
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me.json()["avatar_url"] == urls[1]

    resp = await client.delete(URL, headers=auth_headers)
    assert resp.json()["avatar_url"] is None
    assert (await client.get(urls[1])).status_code == 404


async def test_bad_files(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    huge = picture((8000, 7000), "PNG")  # few bytes, many pixels
    for bad in (svg, b"", picture()[:200], huge, picture() + bytes(10 * 1024 * 1024)):
        resp = await client.put(URL, files={"file": bad}, headers=auth_headers)
        assert resp.status_code == 422
