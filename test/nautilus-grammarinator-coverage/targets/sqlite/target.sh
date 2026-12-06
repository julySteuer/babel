# Settings of the SQLite target, sourced by the Justfile.
G4_REV=87a918f83e312505db4dd3576a0c1569537ab239   # antlr/grammars-v4 commit
GRAMMARS="sql/sqlite/SQLiteLexer.g4 sql/sqlite/SQLiteParser.g4"
START=parse                      # start rule for Babel (Grammarinator takes the first parser rule)
GENERATOR=SQLiteGenerator        # class written by grammarinator-process
SERIALIZER=SimpleSpaceSerializer # Grammarinator: SimpleSpaceSerializer or NoSpaceSerializer
WHITESPACE=auto                  # Babel --whitespace: auto, space, none or skipped
INCLUDES=""                      # include folders below the source folder, besides the folder itself
TOKENS=1500                      # token limit of Grammarinator: AFL++ refuses inputs > 1 MB
EXT=sql
SOURCES="sqlite3.c"              # compiled with the harness; only these count as coverage
DEFINES="-DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION"
LIBS="-lm"

fetch_sources() {  # <directory>
  [ -f "$1/sqlite3.c" ] && return 0
  curl -sSfL https://www.sqlite.org/2025/sqlite-amalgamation-3500400.zip -o "$1/amalgamation.zip"
  unzip -qjo "$1/amalgamation.zip" -d "$1"
}
