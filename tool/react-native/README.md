# Experimental React Native iOS bundle stage

Run from a trusted Expo SDK 58 project with dependencies installed on Linux x64.
Pass a fresh output directory outside your source tree.

```sh
node /path/to/xcross/tool/react-native/bundle-ios.mjs /tmp/ios-resources
```

This standalone prototype covers the JS and image part of the Xcode
“Bundle React Native code and images” phase. It resolves the Expo entry point,
runs Metro for iOS in production mode with one worker, then compiles the JS
with the project's Hermes compiler. Set HERMESC to override the compiler path.
The output contains main.jsbundle and associated resources. Use the same
Hermes version as the target runtime.

Run `sh tool/react-native/docker-smoke.sh` from the repository root with Docker.
The fixture uses Expo 58.0.14 and RN 0.88.0. Installation uses the network.
Bundling runs offline with two CPUs, 5.5 GiB RAM and no swap. The last number
is the build container's cgroup v2 memory.peak in bytes, including file cache.

This does not configure CocoaPods, generate native bindings, compile an iOS
executable, sign an IPA or test runtime compatibility. It is not yet wired
into the Dart CLI. Expo Updates manifests need their own integration.
