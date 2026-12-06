# Settings of the XML target (libxml2), sourced by the Justfile. See targets/sqlite/target.sh for the fields.
G4_REV=87a918f83e312505db4dd3576a0c1569537ab239
GRAMMARS="xml/XMLLexer.g4 xml/XMLParser.g4"
START=document
GENERATOR=XMLGenerator
SERIALIZER=NoSpaceSerializer
# Babel must serialize like Grammarinator. A space between all elements would give `< a >`, which is never well-formed.
# Without one, elements with attributes are not well-formed (the grammar skips the whitespace inside tags).
WHITESPACE=none
TOKENS=1500
EXT=xml
# the core parser, tree and serializer (configure --with-minimum --with-output)
SOURCES="buf.c chvalid.c dict.c entities.c encoding.c error.c globals.c hash.c list.c parser.c parserInternals.c
         SAX2.c threads.c tree.c uri.c valid.c xmlIO.c xmlmemory.c xmlstring.c xmlsave.c"
INCLUDES="include"               # include folders below the source folder, besides the folder itself
DEFINES=""
LIBS="-lm"

fetch_sources() {  # <directory>
  [ -f "$1/config.h" ] && [ -f "$1/include/libxml/xmlversion.h" ] && return 0
  local archive="$1/libxml2.tar.xz"
  curl -sSfL https://download.gnome.org/sources/libxml2/2.15/libxml2-2.15.4.tar.xz -o "$archive"
  echo "98087fd181d9070724f3fbc65c7377db03038eb92bd882374daff44940138821  $archive" | shasum -a 256 -c - >/dev/null
  tar -xJf "$archive" -C "$1" --strip-components=1
  # configure only writes config.h and xmlversion.h: the sources are compiled by the Justfile, like every target
  (cd "$1" && ./configure --quiet --with-minimum --with-output >configure.out 2>&1) || { tail -20 "$1/configure.out" >&2; return 1; }
}
