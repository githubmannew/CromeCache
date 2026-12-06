import json
from chromeosurlscraper import CACHE, ReleaseData

ReleaseData().fetch_once()            # downloads and caches data.json
d = json.loads(CACHE.read_text(encoding="utf-8"))

def show(x, depth=0, max_depth=4):
    pad = "  " * depth
    if depth > max_depth:
        print(pad + "...")
    elif isinstance(x, dict):
        print(pad + f"dict with {len(x)} keys, first: {list(x)[:6]}")
        k = next(iter(x))
        print(pad + f"sample key {k!r}:")
        show(x[k], depth + 1, max_depth)
    elif isinstance(x, list):
        print(pad + f"list of {len(x)}")
        if x:
            show(x[0], depth + 1, max_depth)
    else:
        print(pad + repr(x)[:120])

show(d)