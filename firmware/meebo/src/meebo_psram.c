#include "meebo_psram.h"
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_private/esp_psram_extram.h>

// The SDK board profile compiles Arduino's PSRAM helpers as no-ops. Use the
// same IDF initialization/test/registration sequence before audio allocation.
// Keep this in C: Arduino.h gives the IDF memory-test symbol C++ linkage.
bool meeboInitPsram(void) {
    if (heap_caps_get_total_size(MALLOC_CAP_SPIRAM)) return true;
    if (!esp_psram_is_initialized() && esp_psram_init() != ESP_OK) return false;
    if (!esp_psram_extram_test()) return false;
    return esp_psram_extram_add_to_heap_allocator() == ESP_OK;
}
