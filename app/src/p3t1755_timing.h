/* What only the emulator from the definition knows about the P3T1755. The handwritten one of Zephyr has no time. */

#ifndef P3T1755_TIMING_H_
#define P3T1755_TIMING_H_

#include <stdint.h>

#include <zephyr/drivers/emul.h>

#include "conversion.h"

/* Leaves a temperature in the register, as from an earlier conversion. */
void p3t1755_leave_temperature(const struct emul *target, int16_t sample);

/* How far the conversion was when the driver last read the temperature. */
void p3t1755_get_conversion(const struct emul *target, struct conversion *conversion);

#endif /* P3T1755_TIMING_H_ */
