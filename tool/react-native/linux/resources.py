from pathlib import Path as P
import shutil,json,plistlib,re,os
root=P('/app/ios-resources')
scripts=P('/app/ios/Pods/Target Support Files')/('Pods-'+os.environ['SCHEME'])
bundles=json.load(open('/tools/bundles.json'))
flags=(scripts/(scripts.name+'-resources.sh')).read_text()
names=set(re.findall(r'install_resource "[^"]+/([^/"]+\.bundle)"',flags))
for name in sorted(names):
 out=root/name
 if name=='Settings.bundle':
  shutil.copytree(next(P('/app/modules').glob('*/ios/Settings.bundle')),out,dirs_exist_ok=True)
  continue
 t,info,files=bundles[name]
 out.mkdir(exist_ok=True)
 raw=(P('/app/ios/Pods')/info).read_text().replace('${PODS_DEVELOPMENT_LANGUAGE}','en').replace('${PRODUCT_BUNDLE_IDENTIFIER}','org.cocoapods.'+name[:-7].replace('_','-')).replace('${PRODUCT_NAME}',name[:-7])
 assert '${' not in raw
 (out/'Info.plist').write_bytes(plistlib.dumps(plistlib.loads(raw.encode()),fmt=plistlib.FMT_BINARY))
 for f in files:
  f=P(f)
  if f.suffix=='.xcassets':
   print('Dev assets need actool:',f)
   continue
  shutil.copy2(f,out/f.name)
fw=root/'Frameworks'
fw.mkdir(exist_ok=True)
names2=set(re.findall(r'install_framework "\$\{PODS_XCFRAMEWORKS_BUILD_DIR\}/([^"]+)"',(scripts/(scripts.name+'-frameworks.sh')).read_text()))
for name in names2:
 f=P('/root/pods/XCFrameworkIntermediates')/name
 assert (f/f.stem).is_file(),f
 shutil.copytree(f,fw/f.name,ignore=shutil.ignore_patterns('Headers','PrivateHeaders','Modules','_CodeSignature'),dirs_exist_ok=True)
print(len(names),'bundles',len(names2),'frameworks')
