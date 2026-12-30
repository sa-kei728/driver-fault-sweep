/* The parts of the lines that the program writes. docs/interfaces/program.md describes them. */

#ifndef OUTPUT_H_
#define OUTPUT_H_

#include <stddef.h>
#include <stdint.h>

#include "scenario.h"

/* Bytes as a string of hexadecimal digits. */
void output_bytes(const uint8_t *bytes, size_t length);

/* All areas of the device, as the emulator has them now. */
void output_state(const struct scenario *scenario);

/* The value that the driver gives now, or null when the scenario has none. */
void output_value(const struct scenario *scenario);

/* The bytes that the scenario has read. */
void output_data(const struct scenario *scenario);

/* How far a conversion was when the driver last read the value, or null when the part has none to wait for. */
void output_conversion(const struct emul *emul, get_conversion_t get_conversion);

/* What the program is built with, all scenarios, and all normal checks. */
void output_list(const struct part *const *parts, size_t count);

#endif /* OUTPUT_H_ */
