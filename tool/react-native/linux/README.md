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

The release slice selection, generated Expo provider, full pod install and
native build orchestration still need integration and end-to-end testing.
