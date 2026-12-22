exec(open('/tools/pods.py').read().split('def build')[0])
import shlex,sys
sdk=d+'/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS.sdk'
per=json.load(open('/tools/flags.json'))
release=json.load(open('/tools/release.json'))
for n in sys.argv[1:] or sorted(sources,key=lambda n:len(sources[n][1])):
 out=base/n
 out.mkdir(exist_ok=True)
 conf=P('Pods/Target Support Files')/n/(n+'.release.xcconfig')
 if not conf.exists():continue
 config=conf.read_text()
 vals=dict(re.findall('^([A-Z_]+) = (.*)$',config,re.M))
 vals.update(PODS_ROOT='/app/ios/Pods',SRCROOT='/app/ios/Pods',PODS_CONFIGURATION_BUILD_DIR='/root/pods',PODS_XCFRAMEWORKS_BUILD_DIR='/root/pods/XCFrameworkIntermediates',inherited='')
 def expand(s):
  for i in range(4):s=re.sub(r'\$[({]([\w]+)[)}]',lambda m:vals.get(m[1],''),s)
  return shlex.split(s)
 flags=['-isysroot',sdk,'-target','arm64-apple-ios16.4','-fblocks','-fmodules','-fmodules-cache-path=/root/clangcache','-I','Pods','-I','Pods/Headers/Public','-I',str(out),'-Os','-DNDEBUG','-Wno-everything']+release
 for f in base.rglob('*.framework'):flags+=['-F',str(f.parent)]
 for path in expand(vals.get('HEADER_SEARCH_PATHS','')):flags+=['-I',path]
 for flag in expand(vals.get('GCC_PREPROCESSOR_DEFINITIONS','')):flags+=['-D'+flag]
 flags+=['-I/app/node_modules/@react-native-firebase/app/ios/RNFBApp','-IPods/Headers/Private/NitroModules','-IPods/Headers/Public/PromisesObjC']
 for flag in expand(vals.get('OTHER_CFLAGS','')):
  if flag.startswith('-D'):flags.append(flag)
  if flag.startswith('-fmodule-map-file=') and os.path.exists(flag.split('=',1)[1]):flags.append(flag)
 import concurrent.futures
 pool=concurrent.futures.ThreadPoolExecutor(max_workers=int(os.getenv("JOBS","1")))
 pending=[]
 def compile_one(ff,f,obj,i):
  log=out/('clang%d.log'%i)
  with log.open('w') as stream:r=sp.run(['clang']+ff+['-c',f,'-o',obj],stdout=stream,stderr=stream)
  if r.returncode:
   print(n,i,next((l[:180] for l in log.read_text().splitlines() if 'error:' in l),'failed'),flush=True)
  return not r.returncode
 objs=[]
 for i,f in enumerate(sources[n][1]):
  if f.endswith('.swift'):continue
  obj=str(out/('src%d.o'%i))
  objs.append(obj)
  if os.path.isfile(obj) and n not in os.getenv('REBUILD','').split():continue
  extra=[]
  if f.endswith(('.m','.mm')):extra+=['-fobjc-arc']
  if f.endswith(('.mm','.cc','.cpp')):extra+=['-std=c++20','-stdlib=libc++','-I'+sdk+'/usr/include/c++/v1']
  if f.endswith(('.mm','.cc','.cpp')):
   extra.extend(x for x in expand(vals.get('OTHER_CPLUSPLUSFLAGS','')) if x.startswith('-D'))
   if f.endswith(('.cc','.cpp')) or n in ['ReactCodegen','RNGestureHandler','react-native-safe-area-context','RNScreens','react-native-appsflyer','RNReanimated','RNWorklets','NitroModules','NitroMmkv','react-native-skia']:extra+=['-fno-modules']
  prefix=conf.parent/(n+'-prefix.pch')
  if prefix.exists():extra+=['-include',str(prefix)]
  log=out/'clang.log'
  ff=flags+extra+['-I/root/pods/EXUpdatesInterface','-I/root/pods/Expo','-I/root/pods/EXManifests','-I/root/pods/NitroModules','-I'+d+'/Toolchains/XcodeDefault.xctoolchain/usr/include']
  if f.endswith(('.mm','.cc','.cpp')):
   ff=[x for x in ff if not x.startswith(('-fmodules','-fmodule-map','-fno-modules'))]
  ff+=['-I/root/pods/'+n,'-IPods/Headers/Public/FirebaseSessions','-IPods/Headers/Public/PurchasesHybridCommon','-IPods/Headers/Public/expo-dev-menu']
  if n=='RNScreens':ff+=['-I/app/node_modules/react-native-screens/common/cpp/react/renderer/components/rnscreens','-I/app/node_modules/react-native-screens/cpp','-I/app/node_modules/react-native-screens/ios']
  ff+=expand(per.get(f,''))  # per-file COMPILER_FLAGS may carry $(inherited)
  pending.append(pool.submit(compile_one,ff,f,obj,i))
 pool.shutdown()
 if all(x.result() for x in pending):
  if objs:
   sp.run(['llvm-ar','rcs',str(out/('lib'+n+'.a'))]+objs,check=True)
   print(n,len(objs),'OK',flush=True)
