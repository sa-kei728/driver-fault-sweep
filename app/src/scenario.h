/* What a part has to provide, so that its driver can be tried. */

#ifndef SCENARIO_H_
#define SCENARIO_H_

#include <stdbool.h>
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
	/*
	 * The operation puts the settings of the device back. After an error it is done again, and what
	 * state() gives in the end has to be the same as without a failed transfer.
	 */
	bool restores_state;
	/* Gives the device another value and reads it, as an application does after the operation. */
	int (*check)(const struct emul *emul);
	/* What value() gives after check(), when the driver works. */
	int64_t checked_micro;
};

/* Reads values that differ in sign, size, and fraction, without a failed transfer. */
struct normal_check {
	const char *name;
	const struct emul *emul;
	/* The smallest step of the device. A value that the driver reads may differ by this much. */
	int64_t step_micro;
	const int64_t *values_micro;
	size_t value_count;
	/* Gives the device a value, through the emulator and not through the bus. */
	int (*set)(const struct emul *emul, int64_t micro);
	/* Reads that value with the driver, as an application does. */
	int (*read)(const struct emul *emul, int64_t *micro);
};

struct part {
	const struct scenario *scenarios;
	size_t scenario_count;
	const struct normal_check *checks;
	size_t check_count;
};

extern const struct part p3t1755_part;
extern const struct part adt7420_part;
extern const struct part sb_tsi_part;

#endif /* SCENARIO_H_ */
