from http.server import HTTPServer, BaseHTTPRequestHandler

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"""<!DOCTYPE html>
<html>
<head><title>Hello World</title>
<style>body{font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;background:#0A3450;color:#fff;}
.box{text-align:center;padding:40px;border-radius:12px;background:rgba(255,255,255,0.1);}
h1{font-size:3rem;margin-bottom:8px;color:#22D6D7;}p{color:rgba(255,255,255,0.75);}</style>
</head>
<body><div class="box"><h1>Hello World!</h1><p>Running in Docker &mdash; port 8019</p></div></body>
</html>""")

    def log_message(self, fmt, *args):
        print(f"[{self.address_string()}] {fmt % args}")

if __name__ == "__main__":
    port = 8080
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"Hello World server running on port {port}")
    server.serve_forever()
