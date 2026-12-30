/* p3t1755_timing.h for the handwritten emulator of Zephyr, whose register always has the temperature of now. */

#include "p3t1755_emul.h"
#include "p3t1755_timing.h"

void p3t1755_leave_temperature(const struct emul *target, int16_t sample)
{
	p3t1755_emul_set_temperature(target, sample);
}

void p3t1755_get_conversion(const struct emul *target, struct conversion *conversion)
{
	ARG_UNUSED(target);
	*conversion = (struct conversion){.state = CONVERSION_UNKNOWN};
}
