import json
import threading
from contextlib import contextmanager

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from agent.obs import obs, proof

# The example of the official protocol, which goes with the password supersecretpassword.
AUTHENTICATION = {
    "challenge": "+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=",
    "salt": "lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=",
}


@contextmanager
def studio(password=None):
    """Answers like OBS Studio and remembers what it was asked."""
    asked, active = [], {"Record": False, "Stream": True}

    def visit(link):
        def say(kind, content):
            link.send(json.dumps({"op": kind, "d": content}))

        hello = {"obsWebSocketVersion": "5.5.2", "rpcVersion": 1}
        if password:
            hello["authentication"] = AUTHENTICATION
        say(0, hello)
        identity = json.loads(link.recv())
        assert identity["op"] == 1 and identity["d"]["rpcVersion"] == 1
        # Nobody reads events here, so OBS must not send any.
        assert identity["d"]["eventSubscriptions"] == 0
        if password and identity["d"].get("authentication") != proof(
            password, AUTHENTICATION
        ):
            link.close(4009, "Authentication failed.")
            return
        say(2, {"negotiatedRpcVersion": 1})
        for message in link:
            request = json.loads(message)["d"]
            name = request["requestType"]
            asked.append(name)
            status, data = {"result": True, "code": 100}, None
            if name.startswith("Get"):
                data = {"outputActive": active[name[3:9]], "outputBytes": 0}
            elif active[name[-6:]] == name.startswith("Start"):
                status = {"result": False, "code": 500, "comment": "Not possible now."}
            else:
                active[name[-6:]] = name.startswith("Start")
            answer = {**request, "requestStatus": status}
            say(7, {**answer, "responseData": data} if data else answer)

    with serve(visit, "127.0.0.1", 0, subprotocols=["obswebsocket.json"]) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield {"port": server.socket.getsockname()[1]}, asked
        server.shutdown()


def test_the_password_proof_follows_the_protocol():
    assert (
        proof("supersecretpassword", AUTHENTICATION)
        == "1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4="
    )


def test_obs_reports_and_obeys():
    with studio("a pass wörd") as (cfg, asked):
        cfg["password"] = "a pass wörd"
        assert obs(cfg, "status") == {"recording": False, "streaming": True}
        for action in ("recordStart", "streamStop"):
            assert obs(cfg, action) is None
        assert obs(cfg, "status") == {"recording": True, "streaming": False}
        obs(cfg, "recordStop")
        obs(cfg, "streamStart")
        assert [name for name in asked if not name.startswith("Get")] == [
            "StartRecord",
            "StopStream",
            "StopRecord",
            "StartStream",
        ]


def test_obs_without_a_password_and_a_refused_request():
    with studio() as (cfg, _):
        assert obs(cfg, "status")["streaming"]
        with pytest.raises(RuntimeError, match="Not possible now"):
            obs(cfg, "recordStop")


def test_a_wrong_password_is_an_error():
    with studio("right") as (cfg, asked):
        with pytest.raises(ConnectionClosed, match="Authentication failed"):
            obs({**cfg, "password": "wrong"}, "status")
        assert not asked
