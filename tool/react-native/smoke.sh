#!/bin/sh
# Run in a disposable directory with Expo 58, React 19 and RN 0.88 installed.
set -eu
test ! -e index.js
trap 'cat /sys/fs/cgroup/memory.peak' EXIT
cat > index.js <<'JS'
import { registerRootComponent } from 'expo';
import React from 'react';
import { Image } from 'react-native';
function App() { return React.createElement(Image, { source: require('./dot.png') }); }
registerRootComponent(App);
JS
echo iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII= | base64 -d > dot.png
node "$(dirname "$0")/bundle-ios.mjs" dist
test -s dist/main.jsbundle
cmp dot.png dist/assets/dot.png
wc -c dist/main.jsbundle
