// Compiles the input as a regular expression and matches it against a fixed subject.
#define PCRE2_CODE_UNIT_WIDTH 8
#include <stddef.h>
#include <stdint.h>
#include <pcre2.h>

static const char subject[] = "abcABC 0123\n_- foo@bar.com\xc3\xa9";

int LLVMFuzzerInitialize(int *argc, char ***argv) { return 0; }

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  int err;
  PCRE2_SIZE erroff;
  pcre2_code *re = pcre2_compile((PCRE2_SPTR)data, size, 0, &err, &erroff, NULL);
  if (!re) return 0;
  pcre2_match_data *md = pcre2_match_data_create_from_pattern(re, NULL);
  pcre2_match_context *mc = pcre2_match_context_create(NULL);
  if (md && mc) {
    pcre2_set_match_limit(mc, 10000);  // no catastrophic backtracking
    pcre2_match(re, (PCRE2_SPTR)subject, sizeof(subject) - 1, 0, 0, md, mc);
  }
  pcre2_match_context_free(mc);
  pcre2_match_data_free(md);
  pcre2_code_free(re);
  return 0;
}
