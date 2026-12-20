for dir in /root/pods/*; do
 for file in "$dir"/*-Swift.h; do
  [ -f "$file" ] || continue
  mod=$(basename "$file" -Swift.h)
  map="$dir/$mod.modulemap"
  if [ -f "$map" ] && ! grep -q 'Swift.h' "$map"; then
   printf '\nmodule %s.Swift { header "%s-Swift.h" requires objc }\n' "$mod" "$mod" >> "$map"
  fi
 done
done
