#!/bin/bash
set -euo pipefail
export PODS_ROOT=/app/ios/Pods
cd /app/node_modules/expo-modules-jsi/apple
bash scripts/generate-modulemap.sh
D=/root/.config/xcross/swift-sdks/xcross-darwin.artifactbundle/Developer
SDK=$D/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS.sdk
T=$D/Toolchains/XcodeDefault.xctoolchain/usr
N=ExpoModulesJSI
F="$PWD/Products/$N.xcframework/ios-arm64/$N.framework"
M="$F/Modules/$N.swiftmodule"
C="$PWD/Sources/$N-Cxx/include"
mkdir -p "$M" "$F/Headers" /tmp/jsi/hermes-include
# Only hermes/*.h from the prebuilt Hermes: its destroot also ships jsi/*.h, and a
# second copy of jsi.h next to ReactCommon/jsi redefines every JSI class.
ln -sfn "$PODS_ROOT/hermes-engine/destroot/include/hermes" /tmp/jsi/hermes-include/hermes
printf 'module ExpoModulesJSI_Cxx { requires cplusplus umbrella "%s" export * }\n' "$C" > /tmp/jsi/cxx.modulemap
P="$PODS_ROOT/Headers/Public"
R=/app/node_modules/react-native/ReactCommon
includes=("$C" "$C/Public" /tmp/jsi/hermes-include "$T/include" "$SDK/usr/include/c++/v1" "$P" "$P"/{React-jsi,hermes-engine,React-runtimescheduler,React-rendererconsistency,React-performancetimeline,React-timing,React-debug,React-callinvoker,React-runtimeexecutor,RCT-Folly,ReactNativeDependencies,glog,DoubleConversion,fmt,fast_float} "$R" "$R/jsi" "$R/runtimeexecutor" "$R/callinvoker")
cflags=(-target arm64-apple-ios16.4 -isysroot "$SDK" -std=c++20 -fPIC -O2)
sflags=(-target arm64-apple-ios16.4 -sdk "$SDK" -resource-dir "$T/lib/swift" -swift-version 6 -package-name apple -module-name "$N" -parse-as-library -j 2 -O -whole-module-optimization -enable-library-evolution -no-verify-emitted-module-interface -enable-upcoming-feature NonisolatedNonsendingByDefault -enable-upcoming-feature InferIsolatedConformances -enable-experimental-feature AssumeResilientCxxTypes -Xfrontend -clang-header-expose-decls=has-expose-attr -cxx-interoperability-mode=default -Xcc -std=c++20 -Xcc "-fmodule-map-file=$PWD/.generated/module.modulemap" -Xcc -fmodule-map-file=/tmp/jsi/cxx.modulemap -Xcc -iapinotes-modules -Xcc "$PWD/APINotes")
for path in "${includes[@]}"; do cflags+=("-I$path"); sflags+=(-Xcc "-I$path"); done
for file in Sources/$N-Cxx/*.cpp; do clang++ "${cflags[@]}" -c "$file" -o "/tmp/jsi/$(basename "$file").o"; done
find Sources/$N -name '*.swift' -print0 | xargs -0 swiftc "${sflags[@]}" -emit-module-interface-path "$M/arm64-apple-ios.swiftinterface" -emit-objc-header-path "$F/Headers/$N-Swift.h" -c -o /tmp/jsi/swift.o
sed -i -E '/^extension __ObjC(\.|::)/,/^}/d;/^@usableFromInline$/{N;/_ConstraintThatIsNotPartOfTheAPIOfThisLibrary/d;};/^@available\(\*, unavailable\)$/{N;/_ConstraintThatIsNotPartOfTheAPIOfThisLibrary/d;};/_ConstraintThatIsNotPartOfTheAPIOfThisLibrary/d' "$M/arm64-apple-ios.swiftinterface"
# Same as Expo's build-xcframework.sh: consumers must read only the stripped public interface.
rm -f "$M"/*.private.swiftinterface "$M"/*.package.swiftinterface
cp "$C"/Public/*.h "$F/Headers/"
printf 'module ExpoModulesJSI { header "ExpoModulesJSI-Swift.h" export * explicit module Cxx { requires cplusplus header "NativeState.h" export * } }\n' > "$F/Modules/module.modulemap"
# clang links its runtime by itself, ld64.lld does not: without it `@available` checks leave
# ___isPlatformVersionAtLeast to dynamic_lookup, and dyld finds it nowhere.
rt=("$T"/lib/clang/*/lib/darwin/libclang_rt.ios.a)
test -f "${rt[0]}"
ld64.lld -dylib -arch arm64 -syslibroot "$SDK" -platform_version ios 16.4 "$(python3 -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["Version"])' "$SDK/SDKSettings.plist")" -install_name "@rpath/$N.framework/$N" -undefined dynamic_lookup -L"$SDK/usr/lib/swift" -lSystem -lc++ -lobjc -framework Foundation /tmp/jsi/*.o "${rt[0]}" -o "$F/$N"
python3 - "$F" <<'PY'
import plistlib,sys,pathlib
p=pathlib.Path(sys.argv[1])
(p/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier='org.expo.ExpoModulesJSI',CFBundleExecutable=p.stem,CFBundleName=p.stem,CFBundlePackageType='FMWK',CFBundleVersion='1',CFBundleShortVersionString='1.0',MinimumOSVersion='16.4',CFBundleSupportedPlatforms=['iPhoneOS'])))
PY
