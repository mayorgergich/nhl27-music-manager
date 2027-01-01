"""Is there a newer version? Asks GitHub's public list of releases, and only when the button is pressed. Installs nothing.

Nothing about the player or the computer is sent. Only the number of the newest version is taken from the answer; the page to open is made here from it."""
import http.client, json, os, re, ssl, sys, urllib.request

REPO = "mayorgergich/nhl27-music-manager"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
PAGE = f"https://github.com/{REPO}/releases"
TAG = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})")
# where Linux systems keep the certificates, if Python's own place is empty (the AppImage has no list of its own)
CERTS = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem", "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem")


def number(text):
    m = TAG.fullmatch(str(text).strip())
    return tuple(map(int, m.groups())) if m else None


def newest(releases):
    """The highest version in GitHub's list, "" if there is none. Drafts and other tags do not count."""
    found = [n for r in releases if isinstance(r, dict) and not r.get("draft") and (n := number(r.get("tag_name", "")))] if isinstance(releases, list) else []
    return ".".join(map(str, max(found))) if found else ""


def page(version):
    n = number(version)
    return f"{PAGE}/tag/v{'.'.join(map(str, n))}" if n else PAGE


def context():
    c = ssl.create_default_context()
    if sys.platform != "win32" and not c.get_ca_certs():
        for f in CERTS:
            if os.path.isfile(f):
                c.load_verify_locations(f)
                break
    return c


def fetch():
    r = urllib.request.Request(API, headers={"User-Agent": "nhl27-music-manager", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(r, timeout=10, context=context()) as answer:
        return json.loads(answer.read(4_000_000))


def check(current):
    """("newer", "current" or "failed", the newest version)"""
    try:
        new = newest(fetch())
    except (OSError, ValueError, http.client.HTTPException) as e:          # no connection, GitHub's limit, or not the expected answer
        print(f"update check: {type(e).__name__}: {e}", file=sys.stderr) if sys.stderr else None
        new = ""
    return ("failed" if not new else "newer" if number(new) > number(current) else "current"), new
