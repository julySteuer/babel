// main() of the AFL++ build: reads one input file and hands it to the target's harness.
// afl-clang-fast supplies the coverage instrumentation and the forkserver.
// The llvm-cov build does not use this file, it uses the cov-analysis driver instead.
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

int LLVMFuzzerInitialize(int *argc, char ***argv);
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size);

int main(int argc, char **argv) {
  FILE *f = argc > 1 ? fopen(argv[1], "rb") : NULL;
  if (!f) return 2;
  static uint8_t buf[1 << 20];
  size_t n = fread(buf, 1, sizeof buf, f);
  fclose(f);
  chdir("/");  // keep inputs from writing into the cwd
  alarm(2);    // runaway inputs
  LLVMFuzzerInitialize(&argc, &argv);
  LLVMFuzzerTestOneInput(buf, n);
  return 0;
}
