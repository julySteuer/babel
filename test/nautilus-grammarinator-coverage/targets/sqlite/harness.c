// Runs the input as an SQL script on a fresh in-memory database.
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <sqlite3.h>

int LLVMFuzzerInitialize(int *argc, char ***argv) {
#ifdef AFL_BUILD
  sqlite3_soft_heap_limit64(64 << 20);  // while fuzzing only
#endif
  return 0;
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  sqlite3 *db;
  if (sqlite3_open(":memory:", &db) != SQLITE_OK) return 0;
  char *errmsg = NULL;
  char *sql = sqlite3_malloc((int)size + 1);
  if (sql) {
    memcpy(sql, data, size);
    sql[size] = '\0';
    sqlite3_exec(db, sql, NULL, NULL, &errmsg);
    sqlite3_free(errmsg);
    sqlite3_free(sql);
  }
  sqlite3_close(db);
  return 0;
}
