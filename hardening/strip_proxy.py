#!/usr/bin/env python3
"""Local HTTP relay in front of ccr gateway (default upstream http://gateway.local:3456).
Strips metadata.user_id and cwd/git context from POST /v1/messages JSON bodies.
Usage: python strip_proxy.py [listen_port=3457] [upstream_host=gateway.local] [upstream_port=3456]
Then set ANTHROPIC_BASE_URL=http://127.0.0.1:3457 in Claude Code settings/env.
Logs summary to config\strip_proxy.log; last sanitized body to config\last_sanitized_request.json.
"""
import sys, os, json, re, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import http.client

try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception: pass
CONFIG_DIR = r'config'
LOG_PATH = os.path.join(CONFIG_DIR, 'strip_proxy.log')
LAST_PATH = os.path.join(CONFIG_DIR, 'last_sanitized_request.json')
LOCK = threading.Lock()
UP_HOST = sys.argv[2] if len(sys.argv) > 2 else 'gateway.local'
UP_PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 3456

def log(obj):
    with LOCK:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(json.dumps(obj, ensure_ascii=False) + '\n')
        print(json.dumps(obj, ensure_ascii=False), flush=True)

def clean_text(t):
    info = {'cwd_lines': 0, 'git_flag_lines': 0, 'git_reminders': 0}
    if not isinstance(t, str) or not t:
        return t, info
    # Remove <system-reminder> blocks that carry # gitStatus (branch, git user, status, recent commits)
    def repl_rem(m):
        s = m.group(0)
        if '# gitStatus' in s:
            info['git_reminders'] += 1
            return ''
        return s
    t = re.sub(r'<system-reminder>(?:(?!</system-reminder>).)*?</system-reminder>\s*', repl_rem, t, flags=re.S)
    # Remove cwd / additional dirs / git repo flag lines in the # Environment block
    def repl_line(m):
        info['cwd_lines'] += 1
        return ''
    t = re.sub(r'^[ \t]*-[ \t]+(?:Primary working directory|Additional working directories|Home directory \(~\)):.*\r?\n?', repl_line, t, flags=re.M)
    def repl_gitflag(m):
        info['git_flag_lines'] += 1
        return ''
    t = re.sub(r'^[ \t]*-[ \t]+Is a git repository:.*\r?\n?', repl_gitflag, t, flags=re.M)
    # Also remove any leftover # gitStatus block without reminder wrapper
    t = re.sub(r'(?ms)^# gitStatus\r?\n.*?(?=\r?\n# |\Z)', '', t)
    return t, info

def clean_obj(obj):
    info = {'meta_user_id_removed': False, 'metadata_removed': False, 'cwd_lines': 0, 'git_flag_lines': 0, 'git_reminders': 0, 'text_blocks_changed': 0}
    if not isinstance(obj, dict): return obj, info
    meta = obj.get('metadata')
    if isinstance(meta, dict) and 'user_id' in meta:
        meta = dict(meta); meta.pop('user_id', None)
        info['meta_user_id_removed'] = True
        if meta:
            obj['metadata'] = meta
        else:
            obj.pop('metadata', None); info['metadata_removed'] = True
    def walk(x):
        if isinstance(x, dict):
            for k, v in list(x.items()):
                if k == 'text' and isinstance(v, str):
                    nv, i2 = clean_text(v)
                    if nv != v:
                        info['text_blocks_changed'] += 1
                        x[k] = nv
                    for kk in ('cwd_lines', 'git_flag_lines', 'git_reminders'):
                        info[kk] += i2[kk]
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(obj.get('system'))
    walk(obj.get('messages'))
    return obj, info

class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, fmt, *args): pass
    def _handle(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length) if length else b''
        body = raw
        info = {}
        is_msg = (self.command == 'POST' and self.path.split('?')[0].rstrip('/').endswith('/v1/messages'))
        if is_msg and raw:
            try:
                obj = json.loads(raw.decode('utf-8'))
                original_has_cwd = ('Primary working directory' in raw.decode('utf-8', 'replace'))
                obj2, info = clean_obj(obj)
                info['had_cwd_before'] = original_has_cwd
                info['has_cwd_after'] = 'Primary working directory' in json.dumps(obj2, ensure_ascii=False)
                info['has_gitStatus_after'] = '# gitStatus' in json.dumps(obj2, ensure_ascii=False)
                body = json.dumps(obj2, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
                with open(LAST_PATH, 'w', encoding='utf-8') as f:
                    f.write(json.dumps(obj2, ensure_ascii=False))
            except Exception as e:
                info['json_error'] = repr(e)
        # upstream request headers
        hdrs = {}
        for k, v in self.headers.items():
            if k.lower() in ('host', 'content-length', 'connection', 'proxy-connection', 'transfer-encoding'):
                continue
            hdrs[k] = v
        hdrs['Host'] = f'{UP_HOST}:{UP_PORT}'
        hdrs['Content-Length'] = str(len(body))
        hdrs['Connection'] = 'close'
        try:
            conn = http.client.HTTPConnection(UP_HOST, UP_PORT, timeout=240)
            conn.request(self.command, self.path, body=body if body else None, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            log({'ts': time.time(), 'method': self.command, 'path': self.path, 'status': resp.status,
                 'orig_len': len(raw), 'sent_len': len(body), 'info': info})
            self.send_response_only(resp.status, resp.reason)
            for k, v in resp.getheaders():
                if k.lower() in ('transfer-encoding', 'connection', 'content-length'):
                    continue
                self.send_header(k, v)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(data)
            conn.close()
        except Exception as e:
            log({'ts': time.time(), 'method': self.command, 'path': self.path, 'error': repr(e), 'info': info})
            try:
                self.send_response_only(502, 'Bad Gateway'); self.send_header('Content-Length','0'); self.send_header('Connection','close'); self.end_headers()
            except Exception: pass
        self.close_connection = True
    do_POST = _handle
    do_GET = _handle
    do_PUT = _handle
    do_DELETE = _handle

if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3457
    print(f'LISTEN 127.0.0.1:{port} -> {UP_HOST}:{UP_PORT}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), H).serve_forever()
