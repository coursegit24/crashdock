"""Browser protections shared by the results page, the hosted service and the local play server."""

from __future__ import annotations

import base64
import hashlib
import re

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
LOCAL = {"localhost", "127.0.0.1", "[::1]"}


def policy(html: str = "") -> str:
    """Only our own script files run, plus the inline scripts already in this page, named by their hash."""
    inline = re.findall(r"<script>(.*?)</script>", html, re.S)
    hashes = "".join(f" 'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in inline)
    return (
        f"default-src 'none'; script-src 'self'{hashes}; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'"
    )


def sealed(html: str) -> str:
    """Adds the policy to a page that will be published as a plain file, where no server can send headers."""
    return html.replace(
        '<meta charset="utf-8">',
        f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{policy(html)}">',
        1,
    )


def same_site(host: str, origin: str, bound: str) -> bool:
    """Refuses requests that another website makes to a local server, including through a rebound domain name."""
    name = host.rsplit(":", 1)[0].lower() if not host.endswith("]") else host.lower()
    if name not in LOCAL | {bound.lower()}:
        return False
    return not origin or origin.split("://", 1)[-1].lower() == host.lower()
