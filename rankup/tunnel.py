from ipaddress import ip_address

class TunnelScope:
    def __init__(self, app, port):
        self.app = app
        self.port = port

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and (scope.get("server") or (None, None))[1] == self.port:
            scope = dict(scope)
            scope["rankup.tunnel"] = True
            scope["scheme"] = "https" if scope["type"] == "http" else "wss"
            try:
                address = ip_address(dict(scope.get("headers", [])).get(b"cf-connecting-ip", b"").decode("ascii"))
                if not address.is_global:
                    raise ValueError("non-public address")
                client = str(address)
            except (ValueError, UnicodeDecodeError):
                client = "tunnel"
            scope["client"] = (client, 0)
        await self.app(scope, receive, send)
        