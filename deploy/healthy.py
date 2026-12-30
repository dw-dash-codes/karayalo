"""Docker asks this whether the app works. It fails when the app or its database does not answer."""

import os
from urllib.request import Request, urlopen

host = os.environ["ALLOWED_HOSTS"].split(",")[0]
urlopen(Request("http://127.0.0.1:8000/health/", headers={"Host": host}), timeout=4)  # noqa: S310
