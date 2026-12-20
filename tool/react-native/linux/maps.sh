set -e
for dir in "Pods/Target Support Files/"*; do
  name=${dir##*/}
  map="$dir/$name.modulemap"
  [ -f "$map" ] || continue
  module=$(awk '/^module /{print $2;exit}' "$map")
  [ -n "$module" ] || continue
  dest="/root/pods/$name"
  mkdir -p "$dest"
  cp "$map" "$dest/$module.modulemap"
  if [ -f "$dir/$name-umbrella.h" ]; then cp "$dir/$name-umbrella.h" "$dest/"; fi
done
for fw in "$PWD"/Pods/{*,ReactNativeDependencies/framework/packages/react-native,hermes-engine/destroot/Library/Frameworks/universal,AppsFlyerFramework/binaries/xcframework/full}/*.xcframework/ios-arm64/*.framework /app/node_modules/expo-modules-jsi/apple/Products/*.xcframework/ios-arm64/*.framework; do
 [ -d "$fw" ] || continue
 name=${fw#*/Pods/}; name=${name%%/*}
 case $fw in /app/node_modules/*) name=ExpoModulesJSI;; esac
 case $name in AppsFlyer*) name=$name/Main;; hermes-engine) name=$name/Pre-built;; esac
 d=/root/pods/XCFrameworkIntermediates/$name
 mkdir -p "$d"
 ln -sfn "$fw" "$d/"
done
