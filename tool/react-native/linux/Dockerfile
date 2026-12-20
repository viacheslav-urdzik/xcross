# Linux image for building an Expo / React Native iOS app with XCross.
# Build context: tool/react-native (needs bundle-ios.mjs and linux/).
#   docker build -f tool/react-native/linux/Dockerfile -t xcross-rn tool/react-native
# The Apple SDK is NOT in the image: mount your own XCross Darwin SDK at run time
# (see build.sh). Works on linux/amd64 and linux/arm64.
FROM swift:6.4

ARG TARGETARCH
ARG XCROSS_VERSION=2.3.2
ARG NODE_VERSION=22.22.0
ARG NPM_VERSION=10.9.4
ARG COCOAPODS_VERSION=1.17.0
ARG SWIFT_SYNTAX_VERSION=604.0.0

ENV LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive

# RN ships hermesc only for linux x86_64; on arm64 hosts it runs under binfmt emulation
# (OrbStack / Rosetta) with the x86_64 libc from libc6-amd64-cross.
RUN apt-get update -qq \
 && apt-get install -y --no-install-recommends \
      ruby-full ruby-dev python3 lld-19 unzip zip build-essential libyaml-dev \
      pkg-config libffi-dev curl ca-certificates git rsync libarchive-tools \
 && if [ "$TARGETARCH" = arm64 ]; then \
      apt-get install -y --no-install-recommends libc6-amd64-cross; fi \
 && rm -rf /var/lib/apt/lists/*

RUN case "$TARGETARCH" in amd64) n=x64; x=x64;; arm64) n=arm64; x=arm64;; *) exit 1;; esac \
 && curl -fsSL "https://registry.npmjs.org/node-linux-$n/-/node-linux-$n-$NODE_VERSION.tgz" \
    | tar xz -C /usr/local --strip-components=1 package/bin/node \
 && mkdir -p /opt/npm && curl -fsSL "https://registry.npmjs.org/npm/-/npm-$NPM_VERSION.tgz" \
    | tar xz -C /opt/npm --strip-components=1 \
 && ln -s /opt/npm/bin/npm-cli.js /usr/local/bin/npm && ln -s /opt/npm/bin/npx-cli.js /usr/local/bin/npx \
 && mkdir -p /tools && cd /tmp \
 && curl -fsSLO "https://github.com/arxdeus/xcross/releases/download/v$XCROSS_VERSION/xcross-linux-$x.tar.gz" \
 && curl -fsSLO "https://github.com/arxdeus/xcross/releases/download/v$XCROSS_VERSION/xcross-linux-$x.tar.gz.sha256" \
 && sed 's/ \*/  /' "xcross-linux-$x.tar.gz.sha256" | sha256sum -c - \
 && tar xzf "xcross-linux-$x.tar.gz" -C /tools && rm -f xcross-linux-* \
 && curl -fsSL "https://raw.githubusercontent.com/swiftlang/swift-syntax/$SWIFT_SYNTAX_VERSION/Sources/SwiftCompilerPlugin/CompilerPlugin.swift" \
    -o /tools/CompilerPlugin.swift

RUN gem install cocoapods -v "$COCOAPODS_VERSION" --no-document

COPY bundle-ios.mjs /tools/
COPY linux/ /tools/
# jsDelivr often fails mid pod install; fetch missing specs from the official Specs repo.
RUN bash /tools/cocoapods-cdn.sh && chmod +x /tools/wrap/* /tools/bin/* /tools/build.sh

ENTRYPOINT ["/tools/build.sh"]
