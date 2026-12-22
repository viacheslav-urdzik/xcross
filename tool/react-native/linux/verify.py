#!/usr/bin/env python3
"""Check an unsigned iOS IPA without Apple tools.

Usage: verify.py app.ipa [--min-assets N]
Fails when a Mach-O is not arm64 iOS, when an @rpath / @executable_path / @loader_path
dependency is missing from the bundle, when a binary imports a symbol that the bundled
framework it names does not export (dyld would kill the app at launch), or when the app
lacks Info.plist, Assets.car, main.jsbundle or its frameworks.
"""
import plistlib, struct, sys, zipfile
from typing import NamedTuple, Optional

ARM64 = 0x0100000C
LC_LOAD = {0xC, 0x80000018, 0x8000001F, 0x80000023}  # load, weak, reexport, upward
LC_REEXPORT_DYLIB = 0x8000001F
LC_RPATH = 0x8000001C
LC_BUILD_VERSION = 0x32
LC_SYMTAB = 0x2
LC_DYLD_INFO = {0x22, 0x80000022}
LC_DYLD_EXPORTS_TRIE = 0x80000033
PLATFORM_IOS = 2
FLAT_LOOKUP = 0xFE  # library ordinal of a symbol left to -undefined dynamic_lookup


class Slice(NamedTuple):
    cpu: int
    ftype: int
    deps: list  # install names, in library-ordinal order
    reexports: list
    rpaths: list
    platform: Optional[int]
    imports: list  # (symbol, library ordinal), without weak references
    exports: set


def uleb(data, pos):
    value = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value, pos


def export_trie(trie):
    """Names in a dyld export trie."""
    names, todo = set(), [(0, b'')] if trie else []
    while todo:
        pos, prefix = todo.pop()
        size, pos = uleb(trie, pos)
        if size:
            names.add(prefix.decode())
        pos += size
        children = trie[pos]
        pos += 1
        for _ in range(children):
            end = trie.index(b'\0', pos)
            child, after = uleb(trie, end + 1)
            todo.append((child, prefix + trie[pos:end]))
            pos = after
    return names


def undefined_symbols(data, symoff, nsyms, stroff):
    out = []
    for strx, ntype, _, desc, value in struct.iter_unpack('<IBBHQ', data[symoff:symoff + nsyms * 16]):
        # Skip debug entries, defined and private symbols, common symbols and weak references.
        if ntype & 0xE0 or ntype & 0x0E or not ntype & 1 or value or desc & 0x40:
            continue
        start = stroff + strx
        out.append((data[start:data.index(b'\0', start)].decode(), desc >> 8))
    return out


def macho(data):
    """Return the list of slices, or None if not Mach-O."""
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
    off, deps, reexports, rpaths, platform, imports, exports = 32, [], [], [], None, [], set()
    for _ in range(ncmds):
        cmd, size = struct.unpack('<II', data[off:off + 8])
        if cmd in LC_LOAD or cmd == LC_RPATH:
            name_off = struct.unpack('<I', data[off + 8:off + 12])[0]
            s = data[off + name_off:off + size].split(b'\0', 1)[0].decode()
            (deps if cmd in LC_LOAD else rpaths).append(s)
            if cmd == LC_REEXPORT_DYLIB:
                reexports.append(s)
        elif cmd == LC_BUILD_VERSION:
            platform = struct.unpack('<I', data[off + 8:off + 12])[0]
        elif cmd == LC_SYMTAB:
            symoff, nsyms, stroff = struct.unpack('<III', data[off + 8:off + 20])
            imports = undefined_symbols(data, symoff, nsyms, stroff)
        elif cmd in LC_DYLD_INFO or cmd == LC_DYLD_EXPORTS_TRIE:
            at = off + (8 if cmd == LC_DYLD_EXPORTS_TRIE else 40)
            o, n = struct.unpack('<II', data[at:at + 8])
            exports |= export_trie(data[o:o + n])
        off += size
    return [Slice(cpu & 0xFFFFFFFF, ftype, deps, reexports, rpaths, platform, imports, exports)]


def missing_imports(images, resolved):
    """Imports dyld cannot bind inside the bundle.

    images: path -> Slice; resolved: (path, install name) -> path of the bundled framework.
    Symbols from system libraries were checked by the linker against the SDK. A flat lookup
    was not checked by anything, so some bundled image has to export it.
    """
    def exported(path, seen=()):
        names = set(images[path].exports)
        for d in images[path].reexports:
            target = resolved.get((path, d))
            if target and target not in seen:
                names |= exported(target, (*seen, path))
        return names

    table = {path: exported(path) for path in images}
    anywhere = set().union(*table.values()) if table else set()
    out = []
    for path, image in images.items():
        for symbol, ordinal in image.imports:
            if ordinal == FLAT_LOOKUP:
                if symbol not in anywhere:
                    out.append(f'{path}: {symbol} is not exported by any bundled binary')
            elif 0 < ordinal <= len(image.deps):
                target = resolved.get((path, image.deps[ordinal - 1]))
                if target and symbol not in table[target]:
                    out.append(f'{path}: {symbol} is not exported by {target}')
    return out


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
    exe_rpaths = [r for sl in (macho(z.read(f'{app}/{exe}')) or []) for r in sl.rpaths] if f'{app}/{exe}' in names else []
    binaries, images, resolved = 0, {}, {}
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
        for sl in slices:
            cpu, ftype, deps, rpaths, platform = sl.cpu, sl.ftype, sl.deps, sl.rpaths, sl.platform
            if cpu == ARM64:
                images[n] = sl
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
                found = next((c for c in norm if c in names), None)
                if found:
                    resolved[n, d] = found
                else:
                    errors.append(f'{n}: missing {d}')

    unbound = missing_imports(images, resolved)
    errors += unbound[:40]
    if len(unbound) > 40:
        errors.append(f'... and {len(unbound) - 40} more missing symbols')

    print(f'{apps[0]} {info.get("CFBundleShortVersionString")} ({info.get("CFBundleVersion")}) '
          f'{info.get("CFBundleIdentifier")} min iOS {info.get("MinimumOSVersion")}: '
          f'{binaries} Mach-O, {len(assets)} assets, {len(names)} entries')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        sys.exit(1)
    print('OK')


if __name__ == '__main__':
    main()
