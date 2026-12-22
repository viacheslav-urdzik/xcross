#!/bin/bash
# One-shot unsigned iOS build of an Expo / React Native app on Linux.
#
#   docker run --rm --memory=7g --memory-swap=7g \
#     -v /path/to/app-checkout:/src:ro \
#     -v /path/to/xcross-darwin.artifactbundle:/root/.config/xcross/swift-sdks/xcross-darwin.artifactbundle:ro \
#     -v xcross-rn-cache:/cache -v "$PWD/out":/out \
#     -e APP_ENV=dev -e IOS_BUILD_NUMBER=203 xcross-rn
#
# /src   git checkout of the app (HEAD is exported with git archive; nothing in it is written)
# /cache npm and CocoaPods downloads, kept between builds
# /out   <scheme>-unsigned.ipa, logs/, times.txt; <scheme>.ipa signed for the App Store when
#        /signing is mounted (sign.py) and rcodesign is on PATH
# Env: SCHEME (default: the only ios/*.xcodeproj), JOBS (clang parallelism, default 4),
#      OUT_UID (chown /out to this uid:gid at exit, e.g. a CI runner's "$(id -u):$(id -g)"),
#      anything the app's config reads (APP_ENV, IOS_BUILD_NUMBER, ...).
set -euo pipefail
unset SWIFT_VERSION SWIFT_BRANCH  # swift:* images set these; CocoaPods reads SWIFT_VERSION as the project's.
export LANG=C.UTF-8 CI=1 EXPO_NO_TELEMETRY=1 COCOAPODS_ALLOW_ROOT=1
export PATH=/tools/wrap:/tools/bin:/usr/lib/llvm-19/bin:$PATH
export npm_config_cache=/cache/npm JOBS=${JOBS:-4}

SDK=/root/.config/xcross/swift-sdks/xcross-darwin.artifactbundle
LOGS=/out/logs
mkdir -p "$LOGS" /cache/npm /cache/Library-Caches /cache/cocoapods /root/Library
[ -n "${OUT_UID:-}" ] && trap 'chown -R "$OUT_UID" /out' EXIT
: > /out/times.txt
test -f "$SDK/swift-sdk.json" || { echo "No XCross Darwin SDK mounted at $SDK" >&2; exit 2; }
test -e /src/.git || { echo "Mount the app's git checkout at /src" >&2; exit 2; }

# Downloads persist in /cache: CocoaPods cache + spec repos, Expo / RN prebuilt artifacts.
ln -sfn /cache/Library-Caches /root/Library/Caches
ln -sfn /cache/cocoapods /root/.cocoapods

started=$(date +%s)
step() {  # step <name> <command...>: run with its own log, fail loudly with the log tail
  local name=$1; shift
  local t=$(date +%s)
  echo "==> $name"
  # Background subshell: errexit stays on inside functions (it is ignored under `if`/`||`).
  ( "$@" ) > "$LOGS/$name.log" 2>&1 &
  if ! wait $!; then
    echo "!!! $name failed, last lines of $LOGS/$name.log:" >&2
    tail -40 "$LOGS/$name.log" >&2
    exit 1
  fi
  printf '%-12s %5ss\n' "$name" $(( $(date +%s) - t )) | tee -a /out/times.txt
}
no_errors() {  # no_errors <log> <regex of good lines>: every line of a compile log must be OK
  local bad
  bad=$(grep -v -E "$2" "$1" || true)
  if [ -n "$bad" ]; then echo "!!! errors in $1:" >&2; echo "$bad" | head -20 >&2; exit 1; fi
}

source_tree() {
  git config --global --add safe.directory /src
  rm -rf /app && mkdir /app
  git -C /src archive HEAD | tar -x -C /app
  git -C /src rev-parse HEAD
}
step source source_tree

cd /app
step npm npm ci --no-fund --no-audit
# Expo unpacks precompiled modules with BSD tar flags.
sed -i "s|/usr/bin/tar'|/usr/bin/bsdtar'|g" node_modules/expo-modules-autolinking/scripts/ios/precompiled_modules.rb
step prebuild node_modules/.bin/expo prebuild --platform ios --no-install
# The workspace appears only after pod install; the project is there right after prebuild.
SCHEME=${SCHEME:-$(basename ios/*.xcodeproj .xcodeproj)}
test -d "ios/$SCHEME.xcodeproj" || { echo "Set SCHEME: no single ios/*.xcodeproj" >&2; exit 2; }
export SCHEME
echo "scheme $SCHEME"

step metro node /tools/bundle-ios.mjs /app/ios-resources
step macros bash /tools/plugin.sh
scanner() {
  # Autolinking runs this executable to find the classes declared with @ExpoModule. npm ships it
  # for macOS only, so Expo skips the scan elsewhere: put the Linux build of the same sources in
  # its place and let the scan run here.
  local bin=node_modules/expo-modules-macros/apple/ExpoModulesMacros
  local js=node_modules/expo-modules-autolinking/build/platforms/apple/apple.js
  install -m 755 /root/plugin/ExpoModulesMacros "$bin"
  "$bin" scan-modules node_modules/expo-modules-core
  grep -c "process.platform !== 'darwin'" "$js" | grep -qx 1
  sed -i "s/process.platform !== 'darwin'/process.platform !== 'linux'/" "$js"
}
step scanner scanner
expo_resources() {
  export NODE_ENV=production
  mkdir -p ios-resources/EXUpdates.bundle ios-resources/EXConstants.bundle
  node node_modules/expo-constants/scripts/getAppConfig.js /app /app/ios-resources/EXConstants.bundle ios false production
  node node_modules/expo-updates/utils/build/createUpdatesResources.js ios /app /app/ios-resources/EXUpdates.bundle all index.js production
}
step expo-res expo_resources

cd /app/ios
# Expo's precompiled modules come in two flavors and `pod install` unpacks Debug by default; Xcode's
# build phase would switch them. Debug ones need symbols that a Release React.framework lacks.
export EXPO_PRECOMPILED_FLAVOR=release
step pods-install pod install --allow-root
# Expo's autolinking only prints its errors (e.g. "Scanning for @ExpoModule classes didn't
# complete") and leaves native modules out of the app: stop here instead.
if grep -n '^error: ' "$LOGS/pods-install.log" >&2; then echo '!!! pod install reported errors' >&2; exit 1; fi
release_artifacts() {
  # pod install leaves React, its dependencies and Hermes as Debug; Xcode's build phase
  # would switch them. These scripts write paths relative to cwd: run from Pods.
  cd /app/ios/Pods
  local rn hermes
  rn=$(node -p 'require("/app/node_modules/react-native/package.json").version')
  hermes=$(grep -m1 -oE '^  - hermes-engine \([^)]+' ../Podfile.lock | sed 's/.*(//')
  node /app/node_modules/react-native/sdks/hermes-engine/utils/replace_hermes_version.js -c Release -r "$hermes" -p /app/ios/Pods
  node /app/node_modules/react-native/scripts/replace-rncore-version.js -c Release -r "$rn" -p /app/ios/Pods
  node /app/node_modules/react-native/third-party-podspecs/replace_dependencies_version.js -c Release -r "$rn" -p /app/ios/Pods
  for f in hermes-engine React-Core-prebuilt ReactNativeDependencies; do
    grep -qx Release "$f/.last_build_configuration" || { echo "$f is not Release"; exit 1; }
  done
  for f in */artifacts/.last_build_configuration; do
    [ ! -f "$f" ] || grep -qx release "$f" || { echo "${f%%/*} is not Release"; exit 1; }
  done
}
step release release_artifacts
step jsi bash /tools/jsi.sh

step targets ruby /tools/targets.rb
step maps bash /tools/maps.sh
step frameworks bash /tools/frameworks.sh
swift_pods() {
  # Some pods import the Swift half of another pod's module: build, add the Swift
  # submodules (compat.sh), then build again. The second pass must be clean.
  python3 /tools/pods.py > "$LOGS/swift-pass1.log" 2>&1 || true
  bash /tools/compat.sh
  python3 /tools/pods.py > "$LOGS/swift-pass2.log" 2>&1
}
step swift swift_pods
no_errors "$LOGS/swift-pass2.log" ' OK$'
step clang python3 /tools/fast.py
no_errors "$LOGS/clang.log" ' OK$'

link_app() {
  ln -sfn /root/pods /Release-iphoneos
  local d=/app/ios/build/xcross-ios/intermediates/products/Release
  mkdir -p "$d"
  cp /root/pods/Pods-*/libPods-*.a "$d/"
  cmp Podfile.lock Pods/Manifest.lock
  # XCross would run its own pod install when it sees a Podfile.
  mv Podfile Podfile.saved
  trap 'mv /app/ios/Podfile.saved /app/ios/Podfile' RETURN
  xcross swift build --project "$SCHEME.xcworkspace" --scheme "$SCHEME" --configuration release --ipa
}
step link link_app
package_ipa() {
  python3 /tools/resources.py
  rm -rf /tmp/Payload "/out/$SCHEME-unsigned.ipa"
  python3 /tools/package.py
}
step package package_ipa
step verify python3 /tools/verify.py "/out/$SCHEME-unsigned.ipa"
cat "$LOGS/verify.log"
if [ -f /signing/dist.key ]; then
  # App Store signing: Apple Distribution key + certificate and App Store profiles in /signing,
  # rcodesign on PATH (see sign.py).
  step sign python3 /tools/sign.py "/out/$SCHEME-unsigned.ipa" "/out/$SCHEME.ipa"
  step verify-sig python3 /tools/verify.py "/out/$SCHEME.ipa"
  sha256sum "/out/$SCHEME.ipa"
fi

peak=$(cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo 0)
printf '%-12s %5ss  memory.peak %s MiB\n' total $(( $(date +%s) - started )) $(( peak / 1048576 )) | tee -a /out/times.txt
sha256sum "/out/$SCHEME-unsigned.ipa"
