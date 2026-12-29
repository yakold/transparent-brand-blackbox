# Read-only evidence extractor for Claude Code CLI 2.1.358 (run from anywhere).
# Writes only onto stdout (redirected into evidence\*.txt by the shell).
import hashlib, json, os, re, sys, socket
from collections import Counter

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

BIN = r'C:\Users\<user>\.local\bin\claude.exe'
HOME = r'C:\Users\<user>'
TABLE_LO, TABLE_HI = 95_000_000, 116_000_000  # dense string-table region in this build

def load_bin():
    with open(BIN, 'rb') as f:
        return f.read()

def ctx(data, off, before=140, after=260):
    return repr(data[max(0, off-before):off+after].decode('utf-8', 'replace'))

def mode_inventory():
    print('target:', BIN)
    st = os.stat(BIN)
    print('size:', st.st_size)
    h = hashlib.sha256()
    with open(BIN, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    print('sha256:', h.hexdigest())
    print('--- other claude binaries / versions ---')
    for d in [r'C:\Users\<user>\.local\bin', r'C:\Users\<user>\.local\share\claude\versions', r'C:\Users\<user>\.claude\downloads']:
        print('DIR', d)
        try:
            for n in sorted(os.listdir(d)):
                p = os.path.join(d, n)
                if os.path.isfile(p):
                    print(' ', n, os.path.getsize(p))
        except Exception as e:
            print('  ERR', e)
    print('--- Anthropic desktop / npm locations checked ---')
    cands = [
        r'C:\Users\<user>\AppData\Local\AnthropicClaude', r'C:\Users\<user>\AppData\Roaming\AnthropicClaude',
        r'C:\Users\<user>\AppData\Roaming\Claude', r'C:\Users\<user>\AppData\Local\Claude',
        r'C:\Users\<user>\AppData\Roaming\npm\node_modules\@anthropic-ai\claude-code',
        r'C:\Users\<user>\AppData\Local\pi-node\current\node_modules\@anthropic-ai',
        r'C:\Users\<user>\.bun\install\global\node_modules\@anthropic-ai',
        r'C:\Users\<user>\.claude', r'C:\Users\<user>\.claude.json',
    ]
    for c in cands:
        print(('EXISTS ' if os.path.exists(c) else 'MISSING'), c)
    print('--- .claude top level ---')
    for n in sorted(os.listdir(r'C:\Users\<user>\.claude')):
        p = os.path.join(r'C:\Users\<user>\.claude', n)
        print(' ', n, 'dir' if os.path.isdir(p) else os.path.getsize(p))

def mode_keywords():
    data = load_bin()
    kws = [b'umber-finch', b'umberFinch', b'UmberFinch', b'Finch', b'Umber', b'device_check_token',
           b'device_check', b'deviceCheck', b'heavy-work-worker', b'sendUmberFinch', b'umberFinchAsk',
           b'grant', b'wasm', b'device_id', b'account_uuid', b'accountUuid', b'oauthAccount', b'user_id',
           b'machineID', b'userID', b'setGeneratedMachineID', b'setGeneratedUserID', b'MachineGuid',
           b'Cryptography', b'/etc/machine-id', b'/sys/hypervisor/uuid', b'hypervisorUuid', b'getWslVersion',
           b'TrustedDeviceToken', b'trusted-device', b'device_attestation', b'attest_failed', b'trusted_devices',
           b'Play Integrity', b'PlayIntegrity', b'SafetyNet', b'AndroidKeyStore', b'TPM', b'BitLocker', b'Defender',
           b'SecureBoot', b'SMBIOS', b'Win32_', b'Win32_ComputerSystem', b'Win32_BIOS', b'Win32_VideoController',
           b'Win32_Processor', b'GetExtendedTcpTable', b'frida', b'Frida', b'MinHook', b'minhook',
           b'VirtualBox', b'VMware', b'QEMU', b'Sandboxie', b'Proxifier',
           b'tengu_', b'tengu_init', b'tengu_cli_flags', b'api.anthropic.com', b'ANTHROPIC_BASE_URL',
           b'DISABLE_TELEMETRY', b'DO_NOT_TRACK', b'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC',
           b'DISABLE_ERROR_REPORTING', b'DISABLE_GROWTHBOOK', b'growthbook', b'GrowthBook', b'statsig', b'sentry',
           b'sentry.io', b'datadog', b'Datadog', b'datadoghq.com', b'event_logging', b'/api/eval',
           b'/api/eval-authed/', b'metadata":{"user_id', b'cc_entrypoint', b'claude-cli/2.1.358',
           b'x-claude-code', b'X-Claude-Code-Session-Id', b'x-claude-code-prompt-id', b'x-claude-code-request-class',
           b'x-claude-code-agent-type', b'x-claude-code-parent-agent-id', b'anthropic-client-platform',
           b'anthropic-client-version', b'Environment Info', b'Recent commits', b'Is a git repository',
           b'Version control system', b'Git user', b'Primary working directory', b'Home directory',
           b'Additional working directories', b'OS Version', b'git_remote_url', b'_PROTO_rh',
           b'hypervisorUuid', b'/etc/machine-id', b'sandbox', b'envContext']
    for kw in kws:
        pos = []
        s = 0
        while True:
            i = data.find(kw, s)
            if i < 0:
                break
            pos.append(i)
            s = i + 1
        tbl = [x for x in pos if TABLE_LO <= x <= TABLE_HI]
        print(f'{kw.decode():45s} total={len(pos):5d} table={len(tbl):5d} offsets={pos[:10]}')
        if tbl:
            print('    ctx@%d: %s' % (tbl[0], ctx(data, tbl[0], 100, 180)))

def mode_contexts():
    data = load_bin()
    spans = [
        ('event metadata schema (1p)', 105923400, 1500),
        ('GrowthBook attrs / endpoints', 105874500, 1300),
        ('request body metadata.user_id literal', 111260200, 550),
        ('attribution block cc_entrypoint', 109529700, 450),
        ('env prompt Environment Info', 112380350, 900),
        ('git context prompt', 113764000, 900),
        ('tengu_init log message', 108286880, 300),
        ('tengu_cli_flags', 109072540, 300),
        ('device_check_unavailable', 106633560, 350),
        ('trusted-device messages', 108615560, 800),
        ('trusted-device enrollment logs', 111153600, 950),
        ('TrustedDeviceToken', 106225340, 500),
        ('device_attestation fields', 105844800, 900),
        ('dd-error-tracking', 111279180, 750),
        ('datadog URLs / error tracking', 108294480, 800),
        ('event_logging batch URL', 107634700, 500),
        ('GrowthBook fallback /api/eval', 109729480, 500),
        ('GrowthBook /api/eval-authed', 108184750, 550),
        ('GrowthBook Cloud error ctx', 109728550, 800),
        ('env var list DISABLE_TELEMETRY etc', 105480450, 500),
        ('DISABLE_TELEMETRY feature-flag eval off', 115605150, 420),
        ('telemetry needs on message', 116675520, 380),
        ('DISABLE_ERROR_REPORTING/GROWTHBOOK list', 105502880, 500),
        ('machineID / setGeneratedMachineID', 105664050, 480),
        ('userID / setGeneratedUserID', 105729620, 480),
        ('account_uuid contexts', 105584150, 450),
        ('accountUuid', 105665350, 380),
        ('oauthAccount', 105588050, 380),
        ('HKLM Cryptography', 108016950, 420),
        ('MachineGuid context', 112934700, 420),
        ('Get-CimInstance Win32_Process + /etc/machine-id', 109166850, 600),
        ('process tree PowerShell', 109331650, 650),
        ('sentry host allowlist', 110769200, 500),
        ('statsig lone hit', 108339900, 300),
        ('claude-cli UA', 109535950, 260),
        ('x-claude-code headers', 105572560, 420),
        ('x-claude-code-agent-id / parent', 105575700, 420),
        ('X-Claude-Code-Session-Id', 107774000, 400),
        ('x-client-request-id / request class', 110349700, 450),
        ('git remote show', 105555330, 400),
        ('compile-autoload-dotenv', 70882780, 420),
        ('linux kernel/distro/wsl schema', 105874300, 800),
        ('OpenTelemetry host opt-in (changelog ctx in bin? skip)', 112934600, 500),
    ]
    for label, off, ln in spans:
        print('=' * 90)
        print(label, 'offset', off, '(0x%x)' % off)
        print(data[max(0, off):off + ln].decode('utf-8', 'replace'))
        print()

def mode_config():
    p = os.path.join(HOME, '.claude.json')
    d = json.load(open(p, encoding='utf-8'))
    print('.claude.json top keys:', list(d.keys()))
    print('size', os.path.getsize(p))
    for k in ['userID', 'machineID']:
        v = d.get(k)
        print(k, 'type', type(v).__name__, 'len', len(v) if isinstance(v, str) else None,
              'hex64', bool(isinstance(v, str) and re.fullmatch(r'[0-9a-fA-F]{64}', v)))
    for k in ['cachedFeatureFlags', 'cachedGrowthBookFeatures', 'cachedExperimentFeatures', 'cachedExperimentData']:
        v = d.get(k)
        if isinstance(v, dict):
            print(k, 'dict len', len(v), 'sample keys', list(v.keys())[:5])
    print('has oauthAccount:', 'oauthAccount' in d, '| has accountUuid:', 'accountUuid' in json.dumps(d))
    print('mcpServers names:', list((d.get('mcpServers') or {}).keys()))
    proj = d.get('projects') or {}
    print('projects count', len(proj))
    for name, v in proj.items():
        print(' project', name, 'keys sample', list(v.keys())[:12])
    for fn in ['settings.json', 'settings.local.json']:
        p = os.path.join(HOME, '.claude', fn)
        s = json.load(open(p, encoding='utf-8'))
        print('===', fn, 'size', os.path.getsize(p))
        for k, v in s.items():
            if isinstance(v, dict):
                print(' ', k, 'dict keys:', list(v.keys()))
            elif isinstance(v, list):
                print(' ', k, 'list len', len(v))
            else:
                print(' ', k, type(v).__name__)
        if fn == 'settings.json':
            from urllib.parse import urlparse
            u = s.get('env', {}).get('ANTHROPIC_BASE_URL')
            if u:
                p2 = urlparse(u)
                print('  ANTHROPIC_BASE_URL scheme/host/port:', p2.scheme, p2.hostname, p2.port, 'userinfo:', bool(p2.username or p2.password))
            print('  env key names:', list(s.get('env', {}).keys()))

def mode_telemetry():
    import glob
    files = glob.glob(os.path.join(HOME, '.claude', 'telemetry', '1p_failed_events.*.json'))
    print('files matching 1p_failed_events.*.json:', len(files))
    for fp in files:
        print('file size', os.path.getsize(fp), 'basename pattern 1p_failed_events.<...>.json')
        lines = open(fp, encoding='utf-8').read().splitlines()
        print('lines', len(lines))
        events = Counter()
        field_keys = Counter()
        env_keys = Counter()
        process_keys = Counter()
        addl_keys = Counter()
        top_keys = None
        for ln in lines:
            obj = json.loads(ln)
            if top_keys is None:
                top_keys = list(obj.keys())
            ed = obj.get('event_data') or {}
            events[ed.get('event_name')] += 1
            field_keys.update(ed.keys())
            if isinstance(ed.get('env'), dict):
                env_keys.update(ed['env'].keys())
            import base64
            for k, target in [('process', process_keys), ('additional_metadata', addl_keys)]:
                v = ed.get(k)
                if isinstance(v, str):
                    try:
                        target.update(json.loads(base64.b64decode(v)).keys())
                    except Exception:
                        pass
        print('top keys', top_keys)
        print('event_data keys', sorted(field_keys.keys()))
        print('event names:', dict(events))
        print('env keys', list(env_keys.keys()))
        print('decoded process keys', list(process_keys.keys()))
        print('decoded additional_metadata keys', list(addl_keys.keys()))
        # equality checks without printing values
        eds = [json.loads(l)['event_data'] for l in lines]
        cj = json.load(open(os.path.join(HOME, '.claude.json'), encoding='utf-8'))
        dev_ids = {e.get('device_id') for e in eds}
        sids = {e.get('session_id') for e in eds}
        print('unique device_id count', len(dev_ids), 'equals .claude.json userID:', dev_ids == {cj.get('userID')})
        print('unique session_id count', len(sids), 'equals .claude.json userID:', sids == {cj.get('userID')})
        # does session id appear in ~/.claude/projects file name?
        hits_name = []
        for root, dirs, fs in os.walk(os.path.join(HOME, '.claude', 'projects')):
            for f in fs:
                if any(sid in f for sid in sids if sid):
                    hits_name.append(os.path.relpath(root, os.path.join(HOME, '.claude')))
        print('session_id appears in projects/*.jsonl filename: ', bool(hits_name), 'dirs', sorted(set(hits_name))[:3])
        # one sample nested key list only (no values)
        ed = eds[0]
        print('first event_name', ed.get('event_name'))

if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if which in ('inventory', 'all'):
        mode_inventory()
    if which in ('keywords', 'all'):
        mode_keywords()
    if which in ('contexts', 'all'):
        mode_contexts()
    if which in ('config', 'all'):
        mode_config()
    if which in ('telemetry', 'all'):
        mode_telemetry()
