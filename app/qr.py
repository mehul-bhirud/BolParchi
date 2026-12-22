"""QR code rendering as SVG."""

import io

import segno


def qr_svg(url: str) -> str:
    buffer = io.BytesIO()
    segno.make(url, error="m").save(buffer, kind="svg", scale=8, border=4, unit="px",
                                    dark="#000000", light="#ffffff", xmldecl=False)
    return buffer.getvalue().decode("utf-8")
