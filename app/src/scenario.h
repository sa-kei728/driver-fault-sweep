/* What a device has to provide, so that its driver can be tried. */

#ifndef SCENARIO_H_
#define SCENARIO_H_

#include <stddef.h>
#include <stdint.h>

#include <zephyr/drivers/emul.h>

struct scenario {
	const char *name;
	const struct emul *emul;
	/* Leaves the driver and the device ready for the operation. Its transfers are not counted. */
	int (*prepare)(void);
	/* The operation whose transfers are recorded and failed. */
	int (*operate)(void);
	/* The value that the driver gives to an application now, in millionths of its unit. */
	int (*value)(int64_t *micro);
	/* What the driver has set in the device, read from the emulator and not through the bus. */
	uint32_t (*state)(void);
};

extern const struct scenario scenarios[];
extern const size_t scenario_count;

#endif /* SCENARIO_H_ */
