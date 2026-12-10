// Compiles the input as a Lua chunk (text only). It is never run: scripts could call os.execute or loop forever.
#include <stddef.h>
#include <stdint.h>
#include <lua.h>
#include <lauxlib.h>

int LLVMFuzzerInitialize(int *argc, char ***argv) { return 0; }

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  lua_State *L = luaL_newstate();
  if (!L) return 0;
  luaL_loadbufferx(L, (const char *)data, size, "=fuzz", "t");
  lua_close(L);
  return 0;
}
