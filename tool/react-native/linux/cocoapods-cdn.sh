#!/bin/bash
# CocoaPods' CDN source (jsDelivr) often returns errors under load. Make it fetch each
# missing podspec straight from the official CocoaPods/Specs repository instead.
set -euo pipefail
f=$(gem which cocoapods-core | sed 's/\.rb$//')/cdn_source.rb
grep -q 'raw.githubusercontent.com/CocoaPods/Specs' "$f" && exit 0
sed -i '/loaders << download_file_async(pod_path_relative/d; /def download_file_async(partial_url)/a\      if partial_url.start_with?("Specs/")\n        dest = repo + partial_url\n        dest.dirname.mkpath\n        unless dest.file?\n          system("curl", "-fsSL", "--retry", "3", "https://raw.githubusercontent.com/CocoaPods/Specs/master/" + partial_url, "-o", dest.to_s + ".part") or raise "spec fetch failed: " + partial_url\n          File.rename(dest.to_s + ".part", dest.to_s)\n        end\n        return Promises.fulfilled_future(partial_url, HYDRA_EXECUTOR)\n      end' "$f"
grep -q 'raw.githubusercontent.com/CocoaPods/Specs' "$f"
