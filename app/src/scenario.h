/* What a device has to provide, so that its driver can be tried. */

#ifndef SCENARIO_H_
#define SCENARIO_H_

#include <stddef.h>
#include <stdint.h>

#include <zephyr/drivers/emul.h>

struct scenario {
	const char *name;
	/* The emulator of the device. It also names the device itself. */
	const struct emul *emul;
	/* Leaves the driver and the device ready for the operation. Its transfers are not counted. */
	int (*prepare)(const struct emul *emul);
	/* The operation whose transfers are recorded and failed. */
	int (*operate)(const struct emul *emul);
	/* The value that the driver gives to an application now, in millionths of its unit. */
	int (*value)(const struct emul *emul, int64_t *micro);
	/* What the driver has set in the device, read from the emulator and not through the bus. */
	uint32_t (*state)(const struct emul *emul);
	/* What value() gives after the operation, when no transfer fails and the driver is right. */
	int64_t expected_micro;
};

extern const struct scenario scenarios[];
extern const size_t scenario_count;

#endif /* SCENARIO_H_ */
