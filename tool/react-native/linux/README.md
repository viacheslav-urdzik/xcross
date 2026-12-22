# Linux native build experiments

Work in progress for Expo 58 and React Native 0.88. These scripts are a
checkpoint, not a working clean-build command. Run only on trusted input in a
disposable Linux container. They assume /app, /tools, /root/pods, /out, a private
XCross Darwin SDK, Swift 6.4, LLVM 19, and an already generated CocoaPods workspace.
Do not publish your SDK, credentials, build products or application sources.

* targets.rb exports sources, per-file flags and resource metadata from Pods.
* plugin.sh builds the Expo macros with Swift's host libraries. Provide the matching
  SwiftCompilerPlugin source from swift-syntax as /tools/CompilerPlugin.swift.
* jsi.sh is an unfinished source build for ExpoModulesJSI. Resolve Hermes headers
  before using it. Never ship a CocoaPods placeholder framework.
* maps.sh and frameworks.sh stage module maps and device slices. pods.py and
  fast.py compile Swift and Clang inputs. compat.sh adds generated Swift headers.
  Check all logs for errors even when the script exits successfully. Use fresh
  scratch directories after changing flags. The cache is not dependency-aware.
* resources.py and package.py expect SCHEME, a notification extension, Firebase,
  Expo Updates, and a particular dependency layout. Adapt these to your app.
  Packaging is unsigned. No device or distribution validation is implied.
* verify.py checks the finished IPA, including that every symbol a binary imports from
  a bundled framework is exported by it: dyld kills the app at launch otherwise.

What Xcode does by itself and these scripts must do explicitly, or the app installs and
then crashes at launch:

* Expo's precompiled modules must be the Release flavor (EXPO_PRECOMPILED_FLAVOR), like
  React.framework. `pod install` unpacks Debug by default.
* ld64.lld does not add compiler-rt; `@available` checks need libclang_rt.ios.a.
* Expo scans for @ExpoModule classes with a macOS binary and skips the scan on other
  systems. build.sh installs a Linux build of it and enables the scan. Without it
  ExpoModulesProvider.swift lacks those modules ("Cannot find native module").

The release slice selection, generated Expo provider, full pod install and
native build orchestration still need integration and end-to-end testing.
