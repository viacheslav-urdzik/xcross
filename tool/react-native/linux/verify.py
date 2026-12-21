#!/usr/bin/env python3
"""Check an unsigned iOS IPA without Apple tools.

Usage: verify.py app.ipa [--min-assets N]
Fails when a Mach-O is not arm64 iOS, when an @rpath / @executable_path / @loader_path
dependency is missing from the bundle, or when the app lacks Info.plist, Assets.car,
main.jsbundle or its frameworks.
"""
import plistlib, struct, sys, zipfile

ARM64 = 0x0100000C
LC_LOAD = {0xC, 0x80000018, 0x8000001F, 0x80000023}  # load, weak, reexport, upward
LC_RPATH = 0x8000001C
LC_BUILD_VERSION = 0x32
PLATFORM_IOS = 2


def macho(data):
    """Return list of (cputype, deps, rpaths, platform) slices, or None if not Mach-O."""
    if len(data) < 8:
        return None
    magic = struct.unpack('>I', data[:4])[0]
    if magic in (0xCAFEBABE, 0xCAFEBABF):
        n = struct.unpack('>I', data[4:8])[0]
        size = 20 if magic == 0xCAFEBABE else 32
        out = []
        for i in range(n):
            off = 8 + i * size
            if magic == 0xCAFEBABE:
                _, _, o, s, _ = struct.unpack('>IIIII', data[off:off + 20])
            else:
                _, _, o, s, _, _ = struct.unpack('>IIQQII', data[off:off + 32])
            out += macho(data[o:o + s]) or []
        return out
    if struct.unpack('<I', data[:4])[0] != 0xFEEDFACF:
        return None
    cpu, _, ftype, ncmds, _, _ = struct.unpack('<iiIIII', data[4:28])
    off, deps, rpaths, platform = 32, [], [], None
    for _ in range(ncmds):
        cmd, size = struct.unpack('<II', data[off:off + 8])
        if cmd in LC_LOAD or cmd == LC_RPATH:
            name_off = struct.unpack('<I', data[off + 8:off + 12])[0]
            s = data[off + name_off:off + size].split(b'\0', 1)[0].decode()
            (deps if cmd in LC_LOAD else rpaths).append(s)
        elif cmd == LC_BUILD_VERSION:
            platform = struct.unpack('<I', data[off + 8:off + 12])[0]
        off += size
    return [(cpu & 0xFFFFFFFF, ftype, deps, rpaths, platform)]


def main():
    ipa = sys.argv[1]
    min_assets = int(sys.argv[sys.argv.index('--min-assets') + 1]) if '--min-assets' in sys.argv else 1
    z = zipfile.ZipFile(ipa)
    names = set(z.namelist())
    apps = sorted({n.split('/')[1] for n in names if n.startswith('Payload/') and n.count('/') > 1 and n.split('/')[1].endswith('.app')})
    errors = []
    if len(apps) != 1:
        sys.exit(f'expected one Payload/*.app, found {apps}')
    app = 'Payload/' + apps[0]
    info = plistlib.loads(z.read(app + '/Info.plist'))
    exe = info['CFBundleExecutable']
    for need in (exe, 'Assets.car', 'main.jsbundle'):
        if f'{app}/{need}' not in names:
            errors.append(f'missing {need}')
    # App Store Connect rejects any bundle without these (ITMS-90502 for the extension).
    for plist in sorted(n for n in names if n == f'{app}/Info.plist' or (n.startswith(f'{app}/PlugIns/') and n.endswith('.appex/Info.plist'))):
        p = plistlib.loads(z.read(plist))
        if 'arm64' not in p.get('UIRequiredDeviceCapabilities', []):
            errors.append(f'{plist}: UIRequiredDeviceCapabilities lacks arm64')
        for key in ('UIDeviceFamily', 'MinimumOSVersion'):
            if key not in p:
                errors.append(f'{plist}: no {key}')
    assets = [n for n in names if n.startswith(app + '/assets/') and not n.endswith('/')]
    if len(assets) < min_assets:
        errors.append(f'only {len(assets)} Metro assets (< {min_assets})')

    # dyld resolves @rpath through the rpaths of every image in the load chain, which
    # always ends at the main executable: add its rpaths to every lookup.
    exe_rpaths = [r for sl in (macho(z.read(f'{app}/{exe}')) or []) for r in sl[3]] if f'{app}/{exe}' in names else []
    binaries = 0
    for n in sorted(names):
        if n.endswith('/') or not n.startswith(app + '/'):
            continue
        info_z = z.getinfo(n)
        if info_z.file_size < 1024:
            continue
        head = z.open(n).read(4)
        if head not in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
            continue
        slices = macho(z.read(n))
        if not slices:
            continue
        binaries += 1
        mode = (info_z.external_attr >> 16) & 0o777
        for cpu, ftype, deps, rpaths, platform in slices:
            if cpu != ARM64:
                errors.append(f'{n}: cpu 0x{cpu:x} is not arm64')
            if platform not in (None, PLATFORM_IOS):
                errors.append(f'{n}: platform {platform} is not iOS')
            if ftype == 2 and not mode & 0o111:  # MH_EXECUTE
                errors.append(f'{n}: executable without +x')
            here = n.rsplit('/', 1)[0]
            for d in deps:
                if d.startswith('/usr/lib/') or d.startswith('/System/'):
                    continue
                cands = []
                if d.startswith('@rpath/'):
                    for r in rpaths + exe_rpaths + ['@executable_path/Frameworks']:
                        r = r.replace('@executable_path', app).replace('@loader_path', here)
                        cands.append(r + '/' + d[len('@rpath/'):])
                elif d.startswith('@executable_path/'):
                    cands.append(app + d[len('@executable_path'):])
                elif d.startswith('@loader_path/'):
                    cands.append(here + d[len('@loader_path'):])
                else:
                    errors.append(f'{n}: absolute dependency {d}')
                    continue
                norm = []
                for c in cands:
                    parts = []
                    for p in c.split('/'):
                        if p == '..':
                            parts.pop()
                        elif p not in ('', '.'):
                            parts.append(p)
                    norm.append('/'.join(parts))
                if not any(c in names for c in norm):
                    errors.append(f'{n}: missing {d}')

    print(f'{apps[0]} {info.get("CFBundleShortVersionString")} ({info.get("CFBundleVersion")}) '
          f'{info.get("CFBundleIdentifier")} min iOS {info.get("MinimumOSVersion")}: '
          f'{binaries} Mach-O, {len(assets)} assets, {len(names)} entries')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        sys.exit(1)
    print('OK')


if __name__ == '__main__':
    main()
