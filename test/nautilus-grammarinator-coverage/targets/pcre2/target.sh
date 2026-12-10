# Settings of the PCRE2 target (8-bit library with Unicode, no JIT), sourced by the Justfile. See targets/sqlite/target.sh for the fields.
G4_REV=87a918f83e312505db4dd3576a0c1569537ab239
GRAMMARS="pcre/PCRE.g4"
START=pcre
GENERATOR=PCREGenerator
SERIALIZER=NoSpaceSerializer     # every character of a pattern counts, a space would be a literal
WHITESPACE=none
TOKENS=1500
EXT=txt
SOURCES="src/pcre2_auto_possess.c src/pcre2_chartables.c src/pcre2_chkdint.c src/pcre2_compile.c src/pcre2_config.c
         src/pcre2_context.c src/pcre2_convert.c src/pcre2_dfa_match.c src/pcre2_error.c src/pcre2_extuni.c
         src/pcre2_find_bracket.c src/pcre2_maketables.c src/pcre2_match.c src/pcre2_match_data.c src/pcre2_newline.c
         src/pcre2_ord2utf.c src/pcre2_pattern_info.c src/pcre2_script_run.c src/pcre2_serialize.c src/pcre2_string_utils.c
         src/pcre2_study.c src/pcre2_substitute.c src/pcre2_substring.c src/pcre2_tables.c src/pcre2_ucd.c
         src/pcre2_valid_utf.c src/pcre2_xclass.c"
INCLUDES="src"
DEFINES="-DHAVE_CONFIG_H -DPCRE2_CODE_UNIT_WIDTH=8 -DSUPPORT_UNICODE"
LIBS=""

fetch_sources() {  # <directory>
  [ -f "$1/src/pcre2.h" ] && return 0
  local archive="$1/pcre2.tar.bz2"
  curl -sSfL https://github.com/PCRE2Project/pcre2/releases/download/pcre2-10.44/pcre2-10.44.tar.bz2 -o "$archive"
  echo "d34f02e113cf7193a1ebf2770d3ac527088d485d4e047ed10e5d217c6ef5de96  $archive" | shasum -a 256 -c - >/dev/null
  tar -xjf "$archive" -C "$1" --strip-components=1
  # the generic files are what ./configure would produce without options
  cp "$1/src/config.h.generic" "$1/src/config.h"
  cp "$1/src/pcre2.h.generic" "$1/src/pcre2.h"
  cp "$1/src/pcre2_chartables.c.dist" "$1/src/pcre2_chartables.c"
}
