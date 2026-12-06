# Settings of the JSON target (cJSON), sourced by the Justfile. See targets/sqlite/target.sh for the fields.
G4_REV=87a918f83e312505db4dd3576a0c1569537ab239
GRAMMARS="json/JSON.g4"
START=json
GENERATOR=JSONGenerator
SERIALIZER=NoSpaceSerializer     # JSON needs no whitespace between tokens
TOKENS=1500
EXT=json
SOURCES="cJSON.c"
DEFINES=""
LIBS="-lm"

fetch_sources() {  # <directory>
  local url=https://raw.githubusercontent.com/DaveGamble/cJSON/v1.7.19 f
  for f in cJSON.h cJSON.c; do
    [ -f "$1/$f" ] || { curl -sSfL "$url/$f" -o "$1/$f.tmp" && mv "$1/$f.tmp" "$1/$f"; }
  done
}
