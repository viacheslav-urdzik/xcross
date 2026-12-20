set -eu
d=/root/pods/XCFrameworkIntermediates
mkdir -p "$d/react-native-skia"
for fw in /app/node_modules/expo-image/prebuilds/spm-deps/*/release/*.xcframework/ios-arm64/*.framework; do
 test -d "$fw"
 ln -sfn "$fw" "$d/ExpoImage/"
done
for lib in /app/node_modules/@shopify/react-native-skia/libs/ios/*.xcframework/ios-arm64_arm64e/*.a; do
 test -f "$lib"
 ln -sfn "$lib" "$d/react-native-skia/"
done
