import urllib.error
import urllib.parse
import urllib.request
from unittest import SkipTest

USER_AGENT = "python-urllib"
# Left alone when encoding a URL: its own punctuation, and % so an encoded URL is not encoded twice.
URL_SAFE = "%/:=&?~#+!$,;'@()*[]"


def fetch_url(url: str, timeout_seconds: float = 120.0) -> bytes:
    """The body of an HTTP GET, whole.

    Characters a URL may not carry raw, such as the spaces in the flux
    tower's folder names, are percent-encoded first; a URL already
    encoded is left as it is.

    Parameters
    ----------
    url : str
    timeout_seconds : float, seconds
        For the connection and for each read.

    Returns
    -------
    bytes

    Raises
    ------
    urllib.error.HTTPError
        For a status of 400 or above; ``.code`` holds it.
    urllib.error.URLError, OSError
        When the server cannot be reached or the transfer breaks.
    """
    request = urllib.request.Request(urllib.parse.quote(url, safe=URL_SAFE), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        return response.read()


def t():
    """The OzNet manifest comes back as JSON with a data list; a page that is not there raises with its status.
    Skipped when the server cannot be reached."""
    import json

    try:
        body = fetch_url("https://www.oznet.org.au/mdbdata/jsonData.json", timeout_seconds=30.0)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, OSError) as err:
        raise SkipTest(f"OzNet server not reachable: {err}") from err
    assert len(json.loads(body)["data"]) > 1000
    assert urllib.parse.quote("https://x/JAXA/Weather, radiation and soil/a.xls", safe=URL_SAFE) == "https://x/JAXA/Weather,%20radiation%20and%20soil/a.xls"
    assert urllib.parse.quote("https://x/a%20b.xls?c=1", safe=URL_SAFE) == "https://x/a%20b.xls?c=1"
    try:
        fetch_url("https://www.oznet.org.au/no-such-page-ts2.html", timeout_seconds=30.0)
    except urllib.error.HTTPError as err:
        assert err.code == 404
    else:
        raise AssertionError("expected HTTPError for a missing page")
