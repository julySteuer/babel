# Settings of the Lua target (Lua 5.4 compiler and virtual machine), sourced by the Justfile. See targets/sqlite/target.sh for the fields.
G4_REV=87a918f83e312505db4dd3576a0c1569537ab239
GRAMMARS="lua/LuaLexer.g4 lua/LuaParser.g4"
START=start_
GENERATOR=LuaGenerator
SERIALIZER=SimpleSpaceSerializer # tokens like `local x` need a separator
WHITESPACE=auto
TOKENS=1500
EXT=lua
# the whole core without lua.c/luac.c: the harness compiles and runs each chunk. The standard libraries (lstrlib.c, ...) are not part of the target
SOURCES="src/lapi.c src/lauxlib.c src/lcode.c src/lctype.c src/ldebug.c src/ldo.c src/ldump.c src/lfunc.c src/lgc.c
         src/llex.c src/lmem.c src/lobject.c src/lopcodes.c src/lparser.c src/lstate.c src/lstring.c src/ltable.c
         src/ltm.c src/lundump.c src/lvm.c src/lzio.c"
INCLUDES="src"
DEFINES=""
LIBS="-lm"

fetch_sources() {  # <directory>
  [ -f "$1/src/lparser.c" ] && return 0
  local archive="$1/lua.tar.gz"
  curl -sSfL https://www.lua.org/ftp/lua-5.4.7.tar.gz -o "$archive"
  echo "9fbf5e28ef86c69858f6d3d34eccc32e911c1a28b4120ff3e84aaa70cfbf1e30  $archive" | shasum -a 256 -c - >/dev/null
  tar -xzf "$archive" -C "$1" --strip-components=1
}

# The grammar names a superClass (LuaParserBase) and has a lexer action (this.HandleComment()) and a predicate (this.IsFunctionCall()) in Python/C#/... syntax.
# They only matter for parsing: give the C++ generator an empty base class where the predicate is always true, and drop the action.
prepare_generated() {  # <generated C++ dir> <target dir>
  cat > "$1/LuaParserBase.hpp" <<'HPP'
#pragma once
#include "grammarinator/runtime/Generator.hpp"
#undef TRUE   // the AFL++ headers define TRUE and FALSE, the grammar has rules with these names
#undef FALSE
class LuaParserBase : public grammarinator::runtime::Generator { public: using Generator::Generator; bool IsFunctionCall() { return true; } };
HPP
  sed -i.bak -E '/^[[:space:]]*this\.[A-Za-z0-9_]+\([^)]*\);[[:space:]]*$/d;s/this\./this->/g' "$1/LuaGenerator.hpp" && rm "$1/LuaGenerator.hpp.bak"
}
