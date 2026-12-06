// Parses the input as XML with libxml2 and writes the parsed document back out. No network, no DTD loading.
#include <stddef.h>
#include <stdint.h>
#include <libxml/parser.h>
#include <libxml/tree.h>

int LLVMFuzzerInitialize(int *argc, char ***argv) {
  xmlInitParser();
  return 0;
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  xmlDocPtr doc = xmlReadMemory((const char *)data, (int)size, "input.xml", NULL,
                                XML_PARSE_NONET | XML_PARSE_NOERROR | XML_PARSE_NOWARNING);
  if (doc) {
    xmlChar *out = NULL;
    int length = 0;
    xmlDocDumpMemory(doc, &out, &length);
    xmlFree(out);
    xmlFreeDoc(doc);
  }
  return 0;
}
