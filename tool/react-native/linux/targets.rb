require 'xcodeproj'
require 'json'
p=Xcodeproj::Project.open('/app/ios/Pods/Pods.xcodeproj')
list={}
p.native_targets.each do |t|
 next unless t.product_type.end_with?('library.static')
 files=t.source_build_phase.files_references.compact.map{|r| r.real_path.to_s.sub(Dir.pwd+'/app/','/app/')}.select{|s|s.end_with?('.swift','.m','.mm','.cpp','.c','.cc','.S','.s')}
 list[t.name]=[t.dependencies.map(&:name),files]
end
File.write('/tools/sources.json',JSON.generate(list))
require 'xcodeproj'
require 'json'
p=Xcodeproj::Project.open('/app/ios/Pods/Pods.xcodeproj')
list={}
p.native_targets.each do |t|
 next unless t.product_type.end_with?('.bundle')
 name=t.product_reference.path
 conf=t.build_configurations.find{|c| c.name=='Release'}.build_settings
 list[name]=[t.name,conf['INFOPLIST_FILE'],t.resources_build_phase.files_references.compact.map{|r| r.real_path.to_s.sub(Dir.pwd+'/app/','/app/')}]
end
File.write('/tools/bundles.json',JSON.pretty_generate(list))
require 'xcodeproj'
require 'json'
p=Xcodeproj::Project.open('/app/ios/Pods/Pods.xcodeproj')
list={}
p.native_targets.each do |t|
 t.source_build_phase.files.each do |f|
  next unless f.settings && f.settings['COMPILER_FLAGS']
  list[f.file_ref.real_path.to_s.sub(Dir.pwd+'/app/','/app/')]=f.settings['COMPILER_FLAGS']
 end
end
File.write('/tools/flags.json',JSON.generate(list))
# Defines that the Pods project sets for every target in Release; the per-target xcconfig files lack them.
rel=p.build_configurations.find{|c| c.name=='Release'}.build_settings
defines=Array(rel['GCC_PREPROCESSOR_DEFINITIONS']).map{|d| '-D'+d}+Array(rel['OTHER_CFLAGS'])
defines+=['-DNS_BLOCK_ASSERTIONS=1'] if rel['ENABLE_NS_ASSERTIONS']=='NO'
File.write('/tools/release.json',JSON.generate(defines.select{|d| d =~ /\A-D\w/}))
