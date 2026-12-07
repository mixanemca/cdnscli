"""Render the TUI demo with VHS and disposable, loopback-only provider APIs."""

import json
import os
from pathlib import Path
import shlex
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from urllib.parse import parse_qs, urlsplit


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REGRU_ZONE = "example.com"
CLOUDFLARE_ZONE = "example.net"
NAMECHEAP_ZONE = "example.org"
DEMO_RECORD = f"api.{CLOUDFLARE_ZONE}"


def nameservers(zone):
    return [f"ns1.{zone}", f"ns2.{zone}"]


def records(zone):
    rows = [
        (zone, "A", "192.0.2.10", 1, True),
        (f"api.{zone}", "A", "192.0.2.20", 300, False),
        (f"api.{zone}", "AAAA", "2001:db8::20", 300, False),
        (f"www.{zone}", "CNAME", zone, 1, True),
        (f"mail.{zone}", "A", "198.51.100.25", 3600, False),
        (zone, "MX", f"mail.{zone}", 3600, False),
        (f"_dmarc.{zone}", "TXT", '"v=DMARC1; p=reject"', 3600, False),
    ]
    return [
        {"id": f"{index:032x}", "name": name, "type": kind, "content": content,
         "ttl": ttl, "proxied": proxied}
        for index, (name, kind, content, ttl, proxied) in enumerate(rows, 1)
    ]


class DemoAPI(BaseHTTPRequestHandler):
    zone = {"id": "1" * 32, "name": CLOUDFLARE_ZONE,
            "name_servers": nameservers(CLOUDFLARE_ZONE)}
    records = records(CLOUDFLARE_ZONE)
    listed = set()
    edit_saved = False

    def send_payload(self, payload, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, data, status=200):
        self.send_payload(json.dumps(data).encode(), "application/json", status)

    def reply(self, result, status=200):
        self.send_json({
            "success": status == 200, "errors": [], "messages": [], "result": result,
        }, status)

    def namecheap(self, query):
        command = query.get("Command", [""])[0]
        if command == "namecheap.domains.getList":
            body = (
                f'<DomainGetListResult><Domain ID="1" Name="{NAMECHEAP_ZONE}" />'
                '</DomainGetListResult><Paging><TotalItems>1</TotalItems>'
                '<CurrentPage>1</CurrentPage><PageSize>10</PageSize></Paging>'
            )
        elif command == "namecheap.domains.dns.getList":
            ns = "".join(f"<Nameserver>{name}</Nameserver>"
                         for name in nameservers(NAMECHEAP_ZONE))
            body = (f'<DomainDNSGetListResult Domain="{NAMECHEAP_ZONE}">'
                    f'{ns}</DomainDNSGetListResult>')
            self.listed.add("namecheap")
        elif command == "namecheap.domains.dns.getHosts":
            body = f'<DomainDNSGetHostsResult Domain="{NAMECHEAP_ZONE}" />'
        else:
            self.send_error(404)
            return
        response = (f'<ApiResponse Status="OK"><CommandResponse>{body}'
                    '</CommandResponse></ApiResponse>')
        self.send_payload(response.encode(), "application/xml")

    def regru(self, path):
        if path == "/api/regru2/service/get_list":
            answer = {"services": [{"service_type": "domain", "domain": REGRU_ZONE,
                                    "service_id": 1}]}
        elif path == "/api/regru2/zone/get_resource_records":
            records = [{"subname": "@", "rectype": "NS", "content": name}
                       for name in nameservers(REGRU_ZONE)]
            answer = {"domains": [{"dname": REGRU_ZONE, "result": "success",
                                   "rrs": records}]}
            self.listed.add("regru")
        else:
            self.send_error(404)
            return
        self.send_json({"result": "success", "answer": answer})

    def do_POST(self):
        url = urlsplit(self.path)
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if url.path == "/xml.response":
            self.namecheap(parse_qs(body))
        else:
            self.regru(url.path)

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if url.path == "/client-ip":
            self.send_payload(b"192.0.2.100", "text/plain")
            return
        if url.path == "/xml.response":
            self.namecheap(query)
            return
        if query.get("page", ["1"])[0] != "1":
            self.reply([])
            return
        if url.path == "/zones":
            name = query.get("name", [None])[0]
            if name is None and "per_page" not in query:
                # Keep the startup spinner visible without delaying auth or edits.
                sleep(1.1)
            self.reply([self.zone] if name in (None, CLOUDFLARE_ZONE) else [])
            return
        if url.path.rstrip("/") == f"/zones/{self.zone['id']}/dns_records":
            self.listed.add("cloudflare")
            self.reply(self.records)
            return
        self.reply(None, 404)

    def do_PUT(self):
        path = urlsplit(self.path).path
        if path.startswith(f"/zones/{self.zone['id']}/dns_records/"):
            record_id = path.rsplit("/", 1)[-1]
            for record in self.records:
                if record["id"] == record_id and record["name"] == DEMO_RECORD:
                    length = int(self.headers["Content-Length"])
                    data = json.loads(self.rfile.read(length))
                    if data.get("content") != "192.0.2.25" or data.get("type") != "A":
                        self.reply(None, 400)
                        return
                    record.update(data)
                    DemoAPI.edit_saved = True
                    self.reply(record)
                    return
        self.reply(None, 404)

    def log_message(self, *_args):
        pass


def render():
    with TemporaryDirectory(prefix="cdnscli-demo-") as temp:
        work = Path(temp)
        binary = work / "cdnscli-bin"
        config = work / "demo.json"
        launcher = work / "cdnscli"
        with HTTPServer(("127.0.0.1", 0), DemoAPI) as server:
            # This endpoint never leaves loopback.
            api = f"http://127.0.0.1:{server.server_port}/"  # DevSkim: ignore DS137138
            namecheap_url = f"{api}xml.response"
            # Reuse the Namecheap factory's existing test-only endpoint override.
            namecheap_var = (
                "github.com/mixanemca/cdnscli/internal/providers.namecheapAPIBaseURL"
            )
            subprocess.run([
                "go", "build", "-tags=vhs_demo", "-o", binary,
                "-ldflags", f"-X {namecheap_var}={namecheap_url}", "./docs/demo",
            ], cwd=ROOT, check=True)
            config.write_text(json.dumps({
                "default-provider": "cloudflare",
                "providers": {
                    "cloudflare": {
                        "type": "cloudflare", "credentials": {"api_token": "demo-only"},
                    },
                    "regru": {
                        "type": "regru", "display_name": "Reg.ru",
                        "credentials": {"username": "demo", "password": "demo-only"},
                    },
                    "namecheap": {
                        "type": "namecheap",
                        "credentials": {"api_user": "demo", "api_key": "demo-only"},
                        "options": {"ip_provider_url": f"{api}client-ip"},
                    },
                },
            }), encoding="utf-8")
            args = shlex.join([f"CLOUDFLARE_BASE_URL={api}", str(binary),
                               "--config", str(config)])
            launcher.write_text(
                '#!/bin/sh\nexec env -i TERM="${TERM:-xterm-256color}" '
                f"COLORTERM=truecolor {args}\n", encoding="utf-8",
            )
            launcher.chmod(0o700)
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                gif = work / "tui.gif"
                env = {**os.environ, "PATH": f"{work}{os.pathsep}{os.environ['PATH']}"}
                subprocess.run(["vhs", HERE / "tui.tape", "-o", gif],
                               cwd=ROOT, env=env, check=True)
                missing = {"cloudflare", "namecheap", "regru"} - DemoAPI.listed
                if missing:
                    names = ", ".join(sorted(missing))
                    raise RuntimeError(f"Provider fixtures not listed: {names}")
                if not DemoAPI.edit_saved:
                    raise RuntimeError("The tape did not save the Cloudflare demo record")
                (HERE / gif.name).write_bytes(gif.read_bytes())
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    render()
