#!/usr/bin/env python3
"""App Store Connect API helper for TestFlight on Linux (no Apple tools; JWT signed with openssl).

  testflight.py next-build-number --app APP_ID
  testflight.py distribute --app APP_ID --ipa signed.ipa [--groups all|"Name,Name"]
                           [--notes "What to Test"] [--no-submit]

distribute uploads the IPA with `xcross upload` (its App Store Connect key is set up here),
waits for processing, sets the What to Test notes, adds the build to the beta groups
(all of the app's groups by default) and submits it for beta app review.

Credentials come from the environment, never from arguments:
  ASC_KEY_ID, ASC_ISSUER_ID, ASC_KEY_PATH (the AuthKey_<id>.p8 file).
"""
import argparse, base64, json, os, plistlib, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, zipfile

API = 'https://api.appstoreconnect.apple.com'


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def der_to_raw(sig):
    # ECDSA-Sig-Value ::= SEQUENCE { r INTEGER, s INTEGER } -> r || s, 32 bytes each.
    assert sig[0] == 0x30
    i = 2 if sig[1] < 0x80 else 2 + (sig[1] & 0x7F)
    out = b''
    for _ in range(2):
        assert sig[i] == 0x02
        n = sig[i + 1]
        out += sig[i + 2:i + 2 + n].lstrip(b'\0').rjust(32, b'\0')
        i += 2 + n
    return out


_token = (0, '')


def token():
    global _token
    now = int(time.time())
    if _token[0] > now + 60:
        return _token[1]
    head = b64(json.dumps({'alg': 'ES256', 'kid': os.environ['ASC_KEY_ID'], 'typ': 'JWT'}).encode())
    body = b64(json.dumps({'iss': os.environ['ASC_ISSUER_ID'], 'iat': now, 'exp': now + 1200,
                           'aud': 'appstoreconnect-v1'}).encode())
    sig = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', os.environ['ASC_KEY_PATH']],
                         input=f'{head}.{body}'.encode(), capture_output=True, check=True).stdout
    _token = (now + 1200, f'{head}.{body}.{b64(der_to_raw(sig))}')
    return _token[1]


def call(method, path, body=None, ok=(200, 201, 204)):
    url = path if path.startswith('http') else API + path
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + token(), 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read()
        if e.code in ok:
            return e.code, {}
        try:
            detail = '; '.join(x.get('detail', x.get('title', '')) for x in json.loads(raw).get('errors', []))
        except ValueError:
            detail = raw[:300].decode(errors='replace')
        raise RuntimeError(f'{method} {path}: HTTP {e.code}: {detail}') from None


def call_fresh(method, path, body=None, ok=(200, 201, 204)):
    # A build App Store Connect has just marked VALID can still be unknown to the relationship
    # endpoints for a minute or so (HTTP 404 "no resource of type 'builds'"): retry those.
    for attempt in range(20):
        try:
            return call(method, path, body, ok)
        except RuntimeError as e:
            if 'HTTP 404' not in str(e) or attempt == 19:
                raise
            print(f'{method} {path}: not visible yet, retrying', flush=True)
            time.sleep(15)


def builds(app, **filters):
    q = {'filter[app]': app, 'limit': '50', 'sort': '-uploadedDate', 'fields[builds]': 'version,processingState,uploadedDate'}
    q.update({f'filter[{k}]': v for k, v in filters.items()})
    return call('GET', '/v1/builds?' + urllib.parse.urlencode(q))[1]['data']


def next_build_number(app):
    numbers = [int(b['attributes']['version']) for b in builds(app) if b['attributes']['version'].isdigit()]
    try:
        uploads = call('GET', f'/v1/apps/{app}/buildUploads?limit=50')[1]['data']
        numbers += [int(u['attributes']['cfBundleVersion']) for u in uploads
                    if str(u['attributes'].get('cfBundleVersion', '')).isdigit()]
    except RuntimeError:
        pass  # older API accounts: processed builds are enough
    return max(numbers, default=0) + 1


def ipa_versions(ipa):
    with zipfile.ZipFile(ipa) as z:
        name = next(n for n in z.namelist() if n.count('/') == 2 and n.endswith('.app/Info.plist'))
        info = plistlib.loads(z.read(name))
    return info['CFBundleShortVersionString'], info['CFBundleVersion']


def distribute(a):
    short, number = ipa_versions(a.ipa)
    if a.upload:
        print(f'uploading {short} ({number})', flush=True)
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home)
            subprocess.run(['xcross', 'auth', '--issuer-id', os.environ['ASC_ISSUER_ID'], '--key-id', os.environ['ASC_KEY_ID'],
                            '--private-key', os.environ['ASC_KEY_PATH']], env=env, check=True)
            subprocess.run(['xcross', 'upload', a.ipa, '--app-id', a.app, '--timeout', '60'], env=env, check=True)
    else:
        print(f'not uploading: distributing the uploaded {short} ({number})', flush=True)

    build = None
    for _ in range(90):  # processing usually takes 5-15 minutes
        found = builds(a.app, version=number, **{'preReleaseVersion.version': short})
        if found and found[0]['attributes']['processingState'] == 'VALID':
            build = found[0]['id']
            break
        if found and found[0]['attributes']['processingState'] in ('FAILED', 'INVALID'):
            sys.exit(f'build {number} processing state {found[0]["attributes"]["processingState"]}')
        time.sleep(20)
    if not build:
        sys.exit(f'build {number} did not finish processing')
    print('build', build, 'processed', flush=True)

    if a.notes:
        locs = call_fresh('GET', f'/v1/builds/{build}/betaBuildLocalizations')[1]['data']
        if locs:
            for loc in locs:
                call('PATCH', f'/v1/betaBuildLocalizations/{loc["id"]}',
                     {'data': {'type': 'betaBuildLocalizations', 'id': loc['id'], 'attributes': {'whatsNew': a.notes[:4000]}}})
        else:
            call('POST', '/v1/betaBuildLocalizations', {'data': {'type': 'betaBuildLocalizations',
                 'attributes': {'locale': 'en-US', 'whatsNew': a.notes[:4000]},
                 'relationships': {'build': {'data': {'type': 'builds', 'id': build}}}}})

    groups = call('GET', f'/v1/apps/{a.app}/betaGroups?limit=200')[1]['data']
    if a.groups != 'all':
        wanted = {g.strip() for g in a.groups.split(',') if g.strip()}
        missing = wanted - {g['attributes']['name'] for g in groups}
        if missing:
            sys.exit(f'unknown beta groups: {sorted(missing)}')
        groups = [g for g in groups if g['attributes']['name'] in wanted]
    external = [g for g in groups if not g['attributes'].get('isInternalGroup')]
    internal = [g for g in groups if g['attributes'].get('isInternalGroup')]
    for g in internal:
        if not g['attributes'].get('hasAccessToAllBuilds'):
            call_fresh('POST', f'/v1/betaGroups/{g["id"]}/relationships/builds',
                 {'data': [{'type': 'builds', 'id': build}]}, ok=(204, 409))
    if external:
        call_fresh('POST', f'/v1/builds/{build}/relationships/betaGroups',
             {'data': [{'type': 'betaGroups', 'id': g['id']} for g in external]})
    print('groups:', ', '.join(g['attributes']['name'] for g in internal + external), flush=True)

    if external and a.submit:
        call_fresh('POST', '/v1/betaAppReviewSubmissions', {'data': {'type': 'betaAppReviewSubmissions',
             'relationships': {'build': {'data': {'type': 'builds', 'id': build}}}}}, ok=(201, 409))
        print('submitted for beta app review', flush=True)
    try:
        call('POST', '/v1/buildBetaNotifications', {'data': {'type': 'buildBetaNotifications',
             'relationships': {'build': {'data': {'type': 'builds', 'id': build}}}}}, ok=(201, 409))
    except RuntimeError as e:
        print('notify skipped:', e)  # external testers are notified once beta review approves the build


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    n = sub.add_parser('next-build-number')
    n.add_argument('--app', required=True)
    d = sub.add_parser('distribute')
    d.add_argument('--app', required=True)
    d.add_argument('--ipa', required=True)
    d.add_argument('--groups', default='all')
    d.add_argument('--notes', default='')
    d.add_argument('--no-submit', dest='submit', action='store_false')
    d.add_argument('--no-upload', dest='upload', action='store_false',
                   help='the IPA is already uploaded: only wait for processing and distribute it')
    a = ap.parse_args()
    for v in ('ASC_KEY_ID', 'ASC_ISSUER_ID', 'ASC_KEY_PATH'):
        if not os.environ.get(v):
            sys.exit(f'{v} is not set')
    if a.cmd == 'next-build-number':
        print(next_build_number(a.app))
    else:
        distribute(a)


if __name__ == '__main__':
    main()
