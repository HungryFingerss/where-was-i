import sys

import push
from db import settings

# A test from the laptop: send my own phone a message, the way the server will.
#   python src/try_push.py "Hello from my own server"

sys.stdout.reconfigure(encoding="utf-8")
print(push.send(settings()["my_user_id"], "test", "Where Was I", sys.argv[1] if len(sys.argv) > 1 else "Hello from my own server"))
