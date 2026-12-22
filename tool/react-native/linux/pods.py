import os,json,subprocess as sp,glob,re,pathlib
P=pathlib.Path
d='/root/.config/xcross/swift-sdks/xcross-darwin.artifactbundle/Developer'
base=P('/root/pods')
sources=json.load(open('/tools/sources.json'))
seen=set()
args=['-sdk',d+'/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS.sdk','-target','arm64-apple-ios16.4','-resource-dir',d+'/Toolchains/XcodeDefault.xctoolchain/usr/lib/swift','-j','1','-O','-whole-module-optimization','-parse-as-library','-DCOCOAPODS','-I','Pods/Headers/Public','-Xcc','-I/app/ios/Pods/React-Core-prebuilt/Headers','-Xcc','-I/app/ios/Pods/ReactNativeDependencies/Headers']
for f in base.rglob('*.framework'): args+=['-F',str(f.parent)]
for f in base.glob('*'): args+=['-I',str(f)]
def build(n):
 if n in seen or n not in sources:return
 seen.add(n)
 deps,src=sources[n]
 for x in deps:build(x)
 files=[f for f in src if f.endswith('.swift')]
 out=base/n
 maps=list(out.glob('*.modulemap'))
 if not files or not maps:return
 mod=maps[0].stem
 obj=str(out/(mod+'.o'))
 if os.path.exists(obj):return
 flags=['-load-plugin-executable','/tools/lib/OpenAppleMacrosServer#SwiftUIMacros,ObservationMacros','-load-plugin-executable','/root/plugin/ExpoModulesMacros#ExpoModulesMacros']
 config=P(f'Pods/Target Support Files/{n}/{n}.release.xcconfig').read_text()
 if n in ['ExpoAppMetrics','ExpoObserve']:flags+=['-swift-version','6']
 if n=='RevenueCat':flags+=['-Xfrontend','-enable-cross-import-overlays']
 flags+=['-module-cache-path','/root/cache6','-Xcc','-I/app/ios/Pods/Headers/Public/expo-dev-menu','-Xcc','-I/app/ios/Pods/Headers/Public/EXUpdatesInterface']
 flags+=['-enable-bare-slash-regex','-Xcc','-I/app/ios/Pods/Headers/Public/PromisesObjC','-Xcc','-I/app/ios/Pods/Headers/Private/NitroModules']
 for define in re.findall(r'-Xcc (-D[^ ]+)',config.split('OTHER_SWIFT_FLAGS =')[-1].splitlines()[0]):flags+=['-Xcc',define]
 for path in re.findall(r'-fmodule-map-file=\x22?([^" ]+?\.modulemap)',config):
  path=path.replace('${PODS_ROOT}','/app/ios/Pods').replace('$(PODS_ROOT)','/app/ios/Pods').replace('${PODS_CONFIGURATION_BUILD_DIR}','/root/pods')
  if P(path).exists(): flags+=['-Xcc','-fmodule-map-file='+path]
 if n in ['NitroModules','NitroMmkv']: flags+=['-cxx-interoperability-mode=default','-Xcc','-include','-Xcc','swift/bridging','-Xcc','-I'+d+'/Toolchains/XcodeDefault.xctoolchain/usr/include','-Xcc','-std=c++20','-Xcc','-I'+d+'/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS.sdk/usr/include/c++/v1']
 if '-import-underlying-module' in config:flags+=['-import-underlying-module','-Xcc','-fmodule-map-file='+str(maps[0]),'-Xcc','-I/app/ios/Pods/Headers/Public/'+n]
 log=out/'swift.log'
 cmd=['swiftc']+args+flags+['-module-name',mod,'-emit-module','-emit-module-path',str(out/(mod+'.swiftmodule')),'-emit-objc-header-path',str(out/(mod+'-Swift.h')),'-c','-o',obj]+files
 with log.open('w') as stream:r=sp.run(cmd,stdout=stream,stderr=stream)
 if not r.returncode:sp.run(['llvm-ar','rcs',str(out/('lib'+n+'.a')),obj],check=True)
 print(n, 'OK' if not r.returncode else next((l.strip()[:190] for l in log.read_text().splitlines() if 'error:' in l),'failed'),flush=True)
if __name__ == '__main__':
 for n in sources:build(n)
