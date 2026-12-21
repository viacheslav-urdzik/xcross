from pathlib import Path as P
import shutil,json,plistlib,zipfile,os
scheme=os.environ['SCHEME']
app=P(f'/app/ios/build/xcross-ios/{scheme}.app')
assert (app/scheme).is_file()
payload=P(f'/tmp/Payload/{scheme}.app')
shutil.copytree(app,payload)
shutil.copytree('/app/ios-resources',payload,dirs_exist_ok=True)
info=plistlib.loads((payload/'Info.plist').read_bytes())
assert info['CFBundleExecutable']==scheme
for r in ['main.jsbundle','Expo.plist','GoogleService-Info.plist','EXConstants.bundle/app.config','EXUpdates.bundle/app.manifest','PlugIns/NotificationServiceExtension.appex/NotificationServiceExtension']:
 assert (payload/r).is_file(),r
manifest=json.loads((payload/'EXUpdates.bundle/app.manifest').read_text())
import base64,hashlib
for fw in (payload/'Frameworks').glob('*.framework'):
 (fw/fw.stem).chmod(0o755)
conf=json.loads(P('/app/firebase.json').read_text())['react-native']
info.setdefault('firebase_json_raw',base64.b64encode(json.dumps(conf).encode()).decode())
info.setdefault('FirebaseMessagingAutoInitEnabled',conf['messaging_auto_init_enabled'])
info.setdefault('FirebaseCrashlyticsCollectionEnabled',False)
if info.get('NSBonjourServices')==['_expo._tcp']:info.pop('NSBonjourServices')
if 'Expo Dev Launcher' in info.get('NSLocalNetworkUsageDescription',''):info.pop('NSLocalNetworkUsageDescription')
(payload/'Info.plist').write_bytes(plistlib.dumps(info,fmt=plistlib.FMT_BINARY))
# App extensions get the device keys Xcode writes into every iOS bundle; without
# UIRequiredDeviceCapabilities=arm64 App Store Connect rejects the upload (ITMS-90502).
for ex in (payload/'PlugIns').glob('*.appex'):
 p=ex/'Info.plist'; d=plistlib.loads(p.read_bytes())
 d.setdefault('UIRequiredDeviceCapabilities',['arm64'])
 d.setdefault('UIDeviceFamily',info['UIDeviceFamily'])
 p.write_bytes(plistlib.dumps(d,fmt=plistlib.FMT_BINARY))
for a in manifest['assets']:
 f=payload/a['nsBundleDir']/(a['nsBundleFilename']+'.'+a['type'])
 if hashlib.md5(f.read_bytes()).hexdigest()!=a['packagerHash']:
  assert a['name'] in ('clear-icon','close-icon') and a['scale']==1
  src=P('/app/node_modules/expo-router/assets/react-navigation/elements')/f.name
  assert hashlib.md5(src.read_bytes()).hexdigest()==a['packagerHash']
  a['nsBundleFilename']+='-unscaled'
  shutil.copyfile(src,f.with_name(a['nsBundleFilename']+'.png'))
(payload/'EXUpdates.bundle/app.manifest').write_text(json.dumps(manifest))
missing=[]
for a in manifest['assets']:
 f=payload/a['nsBundleDir']/(a['nsBundleFilename']+'.'+a['type'])
 if not f.is_file() or hashlib.md5(f.read_bytes()).hexdigest()!=a["packagerHash"]:missing.append(str(f))
print('Metro assets',len(manifest['assets']),'missing',len(missing),missing[:2])
assert not missing
with zipfile.ZipFile(f'/out/{scheme}-unsigned.ipa','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
 for f in sorted(payload.rglob('*')):
  if f.is_file() and f.name!='.DS_Store': z.write(f,f.relative_to('/tmp'))
