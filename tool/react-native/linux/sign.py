#!/usr/bin/env python3
"""Sign an unsigned iOS IPA for App Store / TestFlight on Linux with rcodesign.

Usage: sign.py <unsigned.ipa> <signed.ipa> [--signing DIR] [--project DIR]

--signing (default /signing) holds:
  dist.key             unencrypted RSA/EC private key (PEM) of an Apple Distribution certificate
  dist.cer             that certificate (DER, as App Store Connect returns it)
  *.mobileprovision    App Store profiles; each bundle (app and every extension) takes the one
                       whose application-identifier is <team>.<its CFBundleIdentifier>
--project (default /app/ios) is the generated Xcode project: entitlements are read from
  <project>/<target>/*.entitlements, the way Xcode does, then completed from the profile
  (application-identifier, team, aps-environment, get-task-allow, beta-reports-active).
"""
import argparse, glob, os, plistlib, shutil, subprocess, sys, tempfile, zipfile


def profile(path):
    der = subprocess.run(['openssl', 'smime', '-inform', 'der', '-verify', '-noverify', '-in', path],
                         check=True, capture_output=True).stdout
    return plistlib.loads(der)


def resolve(value, team):
    if isinstance(value, str):
        return value.replace('$(AppIdentifierPrefix)', team + '.').replace('$(TeamIdentifierPrefix)', team + '.')
    if isinstance(value, list):
        return [resolve(v, team) for v in value]
    return value


def allowed(value, granted):
    """Is a requested entitlement value covered by the profile's (which may use * wildcards)?"""
    if isinstance(granted, str) and granted.endswith('*'):
        if isinstance(value, list):
            return all(isinstance(v, str) and v.startswith(granted[:-1]) for v in value)
        return isinstance(value, str) and value.startswith(granted[:-1])
    if isinstance(granted, list) and isinstance(value, list):
        return all(any(allowed(v, g) for g in granted) for v in value)
    if isinstance(granted, list):
        return value in granted
    return value == granted or isinstance(value, bool)


def entitlements(project_dir, target, prof):
    pe = prof['Entitlements']
    team = pe['com.apple.developer.team-identifier']
    files = sorted(glob.glob(os.path.join(project_dir, target, '*.entitlements')))
    ents = {}
    for f in files[:1]:
        with open(f, 'rb') as fh:
            ents = {k: resolve(v, team) for k, v in plistlib.load(fh).items()}
    for key, value in list(ents.items()):
        if key not in pe:
            sys.exit(f'{target}: entitlement {key} is not in profile {prof["Name"]}')
        if key == 'aps-environment':
            ents[key] = pe[key]  # development in the project, production in an App Store profile
        elif not allowed(value, pe[key]):
            sys.exit(f'{target}: {key}={value!r} is not allowed by profile {prof["Name"]} ({pe[key]!r})')
    ents['application-identifier'] = pe['application-identifier']
    ents['com.apple.developer.team-identifier'] = team
    ents['get-task-allow'] = False
    if pe.get('beta-reports-active'):
        ents['beta-reports-active'] = True
    return ents, files[:1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ipa')
    ap.add_argument('out')
    ap.add_argument('--signing', default='/signing')
    ap.add_argument('--project', default='/app/ios')
    a = ap.parse_args()

    profiles = {}
    for f in glob.glob(os.path.join(a.signing, '*.mobileprovision')):
        p = profile(f)
        if p.get('Entitlements', {}).get('get-task-allow'):
            continue  # development profile
        profiles[p['Entitlements']['application-identifier']] = (f, p)
    if not profiles:
        sys.exit(f'no distribution profiles in {a.signing}')

    work = tempfile.mkdtemp(prefix='sign-')
    try:
        with zipfile.ZipFile(a.ipa) as z:
            for info in z.infolist():
                path = z.extract(info, work)
                mode = (info.external_attr >> 16) & 0o777
                if mode and not info.is_dir():
                    os.chmod(path, mode)
        apps = glob.glob(os.path.join(work, 'Payload', '*.app'))
        if len(apps) != 1:
            sys.exit(f'expected one Payload/*.app, found {apps}')
        app = apps[0]

        args = ['rcodesign', 'sign', '--pem-file', os.path.join(work, 'key.pem'),
                '--certificate-der-file', os.path.join(a.signing, 'dist.cer')]
        subprocess.run(['openssl', 'pkcs8', '-topk8', '-nocrypt', '-in', os.path.join(a.signing, 'dist.key'),
                        '-out', os.path.join(work, 'key.pem')], check=True)
        os.chmod(os.path.join(work, 'key.pem'), 0o600)

        bundles = [('', app)] + [(os.path.relpath(x, app), x) for x in sorted(glob.glob(os.path.join(app, 'PlugIns', '*.appex')))]
        for scope, bundle in bundles:
            with open(os.path.join(bundle, 'Info.plist'), 'rb') as fh:
                bid = plistlib.load(fh)['CFBundleIdentifier']
            match = [v for k, v in profiles.items() if k.split('.', 1)[1] == bid]
            if not match:
                sys.exit(f'no App Store profile for {bid} in {a.signing}')
            pfile, prof = match[0]
            shutil.copyfile(pfile, os.path.join(bundle, 'embedded.mobileprovision'))
            target = os.path.splitext(os.path.basename(bundle))[0]
            ents, src = entitlements(a.project, target, prof)
            ef = os.path.join(work, (scope.replace('/', '_') or 'app') + '.entitlements')
            with open(ef, 'wb') as fh:
                plistlib.dump(ents, fh)
            args += ['--entitlements-xml-file', f'{scope}:{ef}' if scope else ef]
            print(f'{bid}: profile "{prof["Name"]}", entitlements from {src or "profile only"}: {sorted(ents)}')

        subprocess.run(args + [app], check=True)

        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        tmp_out = a.out + '.part'
        with zipfile.ZipFile(tmp_out, 'w', zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for root, dirs, files in os.walk(os.path.join(work, 'Payload')):
                dirs.sort()
                for name in sorted(files):
                    full = os.path.join(root, name)
                    z.write(full, os.path.relpath(full, work))
        os.replace(tmp_out, a.out)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
