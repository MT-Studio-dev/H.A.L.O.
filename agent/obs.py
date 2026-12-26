"""Watch, start and stop recordings and streams in OBS Studio through its WebSocket server.

https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md
"""

import base64
import hashlib
import json

from websockets.sync.client import connect

HELLO, IDENTIFY, IDENTIFIED, REQUEST, RESPONSE = 0, 1, 2, 6, 7
ACTIONS = {
    "recordStart": "StartRecord",
    "recordStop": "StopRecord",
    "streamStart": "StartStream",
    "streamStop": "StopStream",
}


def digest(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def proof(password, authentication):
    """Shows OBS that this side knows the password without sending it."""
    secret = digest(password + authentication["salt"])
    return digest(secret + authentication["challenge"])


def obs(cfg, action):
    """One short visit: say who we are, ask or act, and leave."""
    with connect(
        f"ws://{cfg.get('host', '127.0.0.1')}:{cfg.get('port', 4455)}",
        subprotocols=["obswebsocket.json"],
        proxy=None,
        open_timeout=3,
        close_timeout=1,
    ) as link:

        def say(kind, content):
            link.send(json.dumps({"op": kind, "d": content}))

        def hear(kind):
            message = json.loads(link.recv(timeout=3))
            if message["op"] != kind:
                raise RuntimeError("Unexpected answer from OBS")
            return message["d"]

        def ask(request):
            say(REQUEST, {"requestType": request, "requestId": request})
            answer = hear(RESPONSE)
            status = answer["requestStatus"]
            if not status["result"]:
                raise RuntimeError(status.get("comment") or f"OBS refused {request}")
            return answer.get("responseData") or {}

        # Without events, OBS only sends what it was asked for.
        identity = {"rpcVersion": 1, "eventSubscriptions": 0}
        if authentication := hear(HELLO).get("authentication"):
            identity["authentication"] = proof(cfg.get("password", ""), authentication)
        say(IDENTIFY, identity)
        hear(IDENTIFIED)
        if action != "status":
            ask(ACTIONS[action])
            return None
        return {
            "recording": ask("GetRecordStatus")["outputActive"],
            "streaming": ask("GetStreamStatus")["outputActive"],
        }
