import socket, ssl, sys
def probe(host, port, proxy=None):
    try:
        if proxy:
            s = socket.create_connection(proxy, timeout=12)
            s.sendall(("CONNECT %s:%d HTTP/1.1\r\nHost: %s:%d\r\n\r\n" % (host, port, host, port)).encode())
            buf = b""
            while b"\r\n\r\n" not in buf:
                d = s.recv(4096)
                if not d: break
                buf += d
            if b"200" not in buf.split(b"\r\n")[0]:
                return "proxy refused: %r" % buf.split(b"\r\n")[0]
        else:
            s = socket.create_connection((host, port), timeout=12)
        ctx = ssl.create_default_context()
        with ctx.wrap_socket(s, server_hostname=host) as t:
            return "TLS ok %s %s" % (t.version(), t.cipher()[0])
    except Exception as e:
        return "FAIL %s: %s" % (type(e).__name__, e)

for target in (("github.com", 443), ("dash.partnerstack.com", 443), ("app.impact.com", 443)):
    print("%-24s direct: %s" % (target[0], probe(*target)))
    print("%-24s proxy: %s" % (target[0], probe(target[0], target[1], ("127.0.0.1", 7897))))
