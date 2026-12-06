// Parses the input as JSON with cJSON and prints the parsed tree back.
#include <stddef.h>
#include <stdint.h>
#include <cJSON.h>

int LLVMFuzzerInitialize(int *argc, char ***argv) { return 0; }

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  cJSON *json = cJSON_ParseWithLength((const char *)data, size);
  if (json) {
    cJSON_free(cJSON_PrintUnformatted(json));
    cJSON_Delete(json);
  }
  return 0;
}
