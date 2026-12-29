# Local MITM HTTP/HTTPS proxy for capturing one Claude Code CLI run.
# Writes only under live\ (certs, capture). Redacts auth headers in logs.
import os, sys, ssl, socket, socketserver, threading, json, time, gzip, zlib, re, urllib.parse, itertools, traceback
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption

BASE = r'live'
CERT_DIR = os.path.join(BASE, 'certs')
CAP = os.path.join(BASE, 'capture')
BODIES = os.path.join(CAP, 'bodies')
os.makedirs(CERT_DIR, exist_ok=True); os.makedirs(BODIES, exist_ok=True)
for enc in ('utf-8', 'replace'):
    pass
try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception: pass

LOCK = threading.Lock()
SEQ = itertools.count(1)
CA_CERT = os.path.join(CERT_DIR, 'ca.crt')
CA_KEY = os.path.join(CERT_DIR, 'ca.key')
leaf_cache = {}
leaf_lock = threading.Lock()
LOG_PATH = os.path.join(CAP, 'requests.jsonl')

def ensure_ca():
    if os.path.exists(CA_CERT) and os.path.exists(CA_KEY): return
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, u'ClaudeRE Local MITM CA'), x509.NameAttribute(NameOID.ORGANIZATION_NAME, u'ClaudeRE')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    with open(CA_KEY, 'wb') as f: f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    with open(CA_CERT, 'wb') as f: f.write(cert.public_bytes(serialization.Encoding.PEM))

def leaf_for(host):
    safe = re.sub(r'[^A-Za-z0-9_.-]', '_', host)
    with leaf_lock:
        if safe in leaf_cache: return leaf_cache[safe]
        crt = os.path.join(CERT_DIR, safe + '.crt'); keyp = os.path.join(CERT_DIR, safe + '.key')
        if not (os.path.exists(crt) and os.path.exists(keyp)):
            ca_key = serialization.load_pem_private_key(open(CA_KEY, 'rb').read(), password=None)
            ca_cert = x509.load_pem_x509_certificate(open(CA_CERT, 'rb').read())
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
            now = datetime.now(timezone.utc)
            try:
                import ipaddress
                alt = x509.IPAddress(ipaddress.ip_address(host))
            except Exception:
                alt = x509.DNSName(host)
            cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_cert.subject)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30))
                    .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                    .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=True, data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
                    .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                    .add_extension(x509.SubjectAlternativeName([alt]), critical=False)
                    .sign(ca_key, hashes.SHA256()))
            with open(keyp, 'wb') as f: f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
            with open(crt, 'wb') as f: f.write(cert.public_bytes(serialization.Encoding.PEM))
        leaf_cache[safe] = (crt, keyp)
        return leaf_cache[safe]

def server_ctx(host):
    crt, keyp = leaf_for(host)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(crt, keyp)
    try: ctx.set_alpn_protocols(['http/1.1'])
    except Exception: pass
    return ctx

class BufSock:
    def __init__(self, sock, initial=b''):
        self.sock = sock; self.buf = bytearray(initial)
    def recv_some(self, n=65536):
        if self.buf:
            d = bytes(self.buf[:n]); del self.buf[:len(d)]; return d
        return self.sock.recv(n)
    def read_until(self, delim, limit=1024*1024):
        while delim not in self.buf:
            d = self.sock.recv(65536)
            if not d: return None
            self.buf.extend(d)
            if len(self.buf) > limit: raise ValueError('header too large')
        idx = self.buf.index(delim)
        out = bytes(self.buf[:idx]); del self.buf[:idx+len(delim)]
        return out
    def read_exact(self, n):
        while len(self.buf) < n:
            d = self.sock.recv(max(65536, n - len(self.buf)))
            if not d: break
            self.buf.extend(d)
        out = bytes(self.buf[:n]); del self.buf[:n]
        return out
    def read_line(self):
        out = self.read_until(b'\r\n', limit=1024*1024)
        return out

def parse_head(head_bytes):
    lines = head_bytes.split(b'\r\n')
    first = lines[0].decode('latin1')
    headers = []
    for ln in lines[1:]:
        if b':' in ln:
            k, v = ln.split(b':', 1)
            headers.append((k.decode('latin1').strip(), v.decode('latin1').strip()))
    return first, headers

def hget(headers, name):
    n = name.lower()
    for k, v in headers:
        if k.lower() == n: return v
    return None

def read_request(bs):
    head = bs.read_until(b'\r\n\r\n')
    if head is None or head == b'': return None
    first, headers = parse_head(head)
    # request line: METHOD TARGET HTTP/1.1
    parts = first.split(' ', 2)
    method = parts[0]; target = parts[1] if len(parts) > 1 else ''
    te = (hget(headers, 'transfer-encoding') or '').lower()
    body = b''
    if 'chunked' in te:
        chunks = []
        while True:
            szline = bs.read_line()
            if szline is None: break
            szline = szline.split(b';', 1)[0].strip()
            if not szline: continue
            try: sz = int(szline, 16)
            except Exception: break
            if sz == 0:
                # read trailer lines until blank
                while True:
                    tr = bs.read_line()
                    if tr is None or tr == b'': break
                break
            chunks.append(bs.read_exact(sz))
            bs.read_exact(2)  # CRLF
        body = b''.join(chunks)
    else:
        cl = hget(headers, 'content-length')
        if cl:
            try: body = bs.read_exact(int(cl))
            except Exception: body = b''
    if body is None: body = b''
    return method, target, headers, body

def redact_headers(headers):
    sens = {'authorization', 'proxy-authorization', 'x-api-key', 'cookie', 'set-cookie', 'anthropic-api-key', 'api-key', 'x-goog-api-key', 'x-hf-token'}
    out = []
    for k, v in headers:
        if k.lower() in sens:
            out.append([k, '<redacted>'])
        else:
            out.append([k, v])
    return out

def decode_body(raw, headers):
    enc = (hget(headers, 'content-encoding') or '').lower()
    data = raw
    try:
        if 'gzip' in enc or raw[:2] == b'\x1f\x8b':
            data = gzip.decompress(raw)
        elif 'deflate' in enc:
            try: data = zlib.decompress(raw)
            except Exception: data = zlib.decompress(raw, -zlib.MAX_WBITS)
    except Exception:
        data = raw
    return data

def log_req(entry):
    with LOCK:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')

def save_body(n, method, host, path, raw, headers):
    safe_host = re.sub(r'[^A-Za-z0-9_.-]', '_', host)
    safe_path = re.sub(r'[^A-Za-z0-9_.-]', '_', path)[:80] or 'root'
    base = f'{n:03d}_{method}_{safe_host}_{safe_path}'
    rawp = os.path.join(BODIES, base + '.raw'); open(rawp, 'wb').write(raw)
    dec = decode_body(raw, headers)
    decp = os.path.join(BODIES, base + '.decoded')
    open(decp, 'wb').write(dec)
    return os.path.relpath(rawp, BASE), os.path.relpath(decp, BASE), len(raw), len(dec), hget(headers, 'content-encoding') or ''

def forward_and_reply(client, scheme, host, port, method, target, headers, body, n):
    # target may be absolute URI or origin-form
    if scheme == 'http' and target.startswith('http://'):
        u = urllib.parse.urlsplit(target)
        host = u.hostname or host; port = u.port or port or 80
        path = u.path or '/'
        if u.query: path += '?' + u.query
    elif scheme == 'http' and target.startswith('https://'):
        u = urllib.parse.urlsplit(target)
        host = u.hostname or host; port = u.port or 443
        path = u.path or '/'
        if u.query: path += '?' + u.query
    else:
        path = target or '/'
    out_headers = []
    for k, v in headers:
        kl = k.lower()
        if kl in ('proxy-connection', 'proxy-authorization', 'connection', 'transfer-encoding', 'content-length'):
            continue
        out_headers.append((k, v))
    if body or method in ('POST', 'PUT', 'PATCH'):
        out_headers.append(('Content-Length', str(len(body))))
    out_headers.append(('Connection', 'close'))
    reqbytes = (f'{method} {path} HTTP/1.1\r\n' + ''.join(f'{k}: {v}\r\n' for k, v in out_headers) + '\r\n').encode('latin1') + body
    sock = socket.create_connection((host, port), timeout=60)
    usock = sock
    if scheme == 'https':
        uctx = ssl.create_default_context()
        try: uctx.set_alpn_protocols(['http/1.1'])
        except Exception: pass
        usock = uctx.wrap_socket(sock, server_hostname=host)
    usock.settimeout(180)
    usock.sendall(reqbytes)
    resp = bytearray()
    while True:
        try: d = usock.recv(65536)
        except socket.timeout: break
        if not d: break
        resp.extend(d)
    try: usock.close()
    except Exception: pass
    status = ''
    rheaders = {}
    try:
        idx = resp.index(b'\r\n\r\n')
        rhead = bytes(resp[:idx]).split(b'\r\n')
        status = rhead[0].decode('latin1', 'replace')
        for ln in rhead[1:]:
            if b':' in ln:
                k, v = ln.split(b':', 1)
                if k.lower() in (b'content-type', b'content-encoding', b'content-length', b'connection'):
                    rheaders[k.decode('latin1').lower()] = v.decode('latin1').strip()
    except Exception: pass
    rawp, decp, rawlen, declen, cenc = save_body(n, method, host, path, body, headers)
    entry = {
        'n': n, 'ts': time.time(), 'scheme': scheme, 'host': host, 'port': port, 'method': method,
        'path': path, 'headers': redact_headers(headers), 'req_body_raw': rawp, 'req_body_decoded': decp,
        'req_raw_len': rawlen, 'req_decoded_len': declen, 'content_encoding': cenc,
        'status': status, 'resp_headers': rheaders, 'resp_len': len(resp),
    }
    log_req(entry)
    print(f'[{n}] {method} {scheme}://{host}:{port}{path} -> {status} req={rawlen}B dec={declen}B resp={len(resp)}B', flush=True)
    client.sendall(bytes(resp))
    return entry

class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            self._handle()
        except Exception as e:
            print('handler error:', repr(e), traceback.format_exc(), flush=True)

    def _handle(self):
        conn = self.request
        conn.settimeout(60)
        bs = BufSock(conn)
        head = bs.read_until(b'\r\n\r\n')
        if not head: return
        first, headers = parse_head(head)
        parts = first.split(' ', 2)
        method = parts[0]; target = parts[1] if len(parts) > 1 else ''
        if method.upper() == 'CONNECT':
            hostport = target
            host, port = (hostport.rsplit(':', 1) + ['443'])[:2] if ':' in hostport else (hostport, 443)
            try: port = int(port)
            except Exception: port = 443
            print(f'CONNECT {host}:{port}', flush=True)
            log_req({'n': 0, 'type': 'CONNECT', 'target': hostport, 'ts': time.time()})
            conn.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            ctx = server_ctx(host)
            try:
                tls = ctx.wrap_socket(conn, server_side=True)
            except Exception as e:
                print('TLS accept error for', host, repr(e), flush=True); return
            tls.settimeout(60)
            tbs = BufSock(tls)
            # one request per connection
            req = read_request(tbs)
            if not req:
                try: tls.close()
                except Exception: pass
                return
            m, tgt, hdrs, body = req
            n = next(SEQ)
            forward_and_reply(tls, 'https', host, port, m, tgt, hdrs, body, n)
            try: tls.close()
            except Exception: pass
        else:
            n = next(SEQ)
            # absolute-form HTTP proxy request; may have body
            # re-read body using Content-Length from bs? We already consumed head only; read body manually by wrapping read_request? Simpler reconstruct request bytes? Use bs to read body.
            # We have headers; read body by content-length/chunked similar to read_request:
            te = (hget(headers, 'transfer-encoding') or '').lower(); body = b''
            if 'chunked' in te:
                chunks = []
                while True:
                    szline = bs.read_line()
                    if szline is None: break
                    szline = szline.split(b';', 1)[0].strip()
                    if not szline: continue
                    try: sz = int(szline, 16)
                    except Exception: break
                    if sz == 0:
                        while True:
                            tr = bs.read_line()
                            if tr is None or tr == b'': break
                        break
                    chunks.append(bs.read_exact(sz)); bs.read_exact(2)
                body = b''.join(chunks)
            else:
                cl = hget(headers, 'content-length')
                if cl:
                    try: body = bs.read_exact(int(cl))
                    except Exception: pass
            u = urllib.parse.urlsplit(target)
            scheme = u.scheme or 'http'
            host = u.hostname or (hget(headers, 'host') or '').split(':')[0]
            port = u.port or (443 if scheme == 'https' else 80)
            forward_and_reply(conn, scheme, host, port, method, target, headers, body, n)
            try: conn.close()
            except Exception: pass

class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

if __name__ == '__main__':
    ensure_ca()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18899
    print('CA', CA_CERT, flush=True)
    print('LISTEN', port, flush=True)
    srv = Server(('127.0.0.1', port), Handler)
    srv.serve_forever()
