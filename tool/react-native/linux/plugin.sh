set -e
cd /app/node_modules/expo-modules-macros/apple
mkdir -p /root/plugin
H=/usr/lib/swift/host
flags=(-I "$H" -L "$H" -Xlinker -rpath -Xlinker "$H" -parse-as-library -j 1 -O -whole-module-optimization -I /root/plugin)
swiftc "${flags[@]}" -module-name SwiftCompilerPlugin -emit-module -emit-module-path /root/plugin/SwiftCompilerPlugin.swiftmodule -c /tools/CompilerPlugin.swift -o /root/plugin/c.o
find Sources/ExpoModulesScanner -name '*.swift' -print0 | xargs -0 swiftc "${flags[@]}" -module-name ExpoModulesScanner -emit-module -emit-module-path /root/plugin/ExpoModulesScanner.swiftmodule -c -o /root/plugin/s.o
find Sources/ExpoModulesMacros -name '*.swift' -print0 | xargs -0 swiftc "${flags[@]}" -module-name ExpoModulesMacros /root/plugin/{s,c}.o -o /root/plugin/ExpoModulesMacros
