// Compiles the input as a Lua chunk (text only) and runs it, so it covers the compiler and the virtual machine.
// Like fuzz_lua.c in OSS-Fuzz, it loads no standard libraries: a script has no os, io, print, ... and cannot leave the process.
// Endless loops and strings that double in a loop end with a normal Lua error, instead of costing the full timeout (2s).
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <lua.h>
#include <lauxlib.h>

#define MAX_INSTRUCTIONS 20000
#define MAX_MEMORY (16u << 20)

static void *limited_alloc(void *ud, void *ptr, size_t osize, size_t nsize) {
  size_t *used = ud;
  if (!ptr) osize = 0;  // for a new block, osize is the type of the object
  if (nsize == 0) {
    free(ptr);
    *used -= osize;
    return NULL;
  }
  if (nsize > osize && nsize - osize > MAX_MEMORY - *used) return NULL;
  void *block = realloc(ptr, nsize);
  if (block) *used = *used - osize + nsize;
  return block;
}

static void stop(lua_State *L, lua_Debug *ar) { luaL_error(L, "too many instructions"); }

int LLVMFuzzerInitialize(int *argc, char ***argv) { return 0; }

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  size_t used = 0;
  lua_State *L = lua_newstate(limited_alloc, &used);
  if (!L) return 0;
  if (luaL_loadbufferx(L, (const char *)data, size, "=fuzz", "t") == LUA_OK) {
    lua_sethook(L, stop, LUA_MASKCOUNT, MAX_INSTRUCTIONS);
    lua_pcall(L, 0, 0, 0);
  }
  lua_close(L);
  return 0;
}
