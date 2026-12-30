/* What a part has to provide, so that its driver can be tried. */

#ifndef SCENARIO_H_
#define SCENARIO_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/drivers/emul.h>

#include "conversion.h"

/* Bytes that follow each other in the registers or in the memory of a device. */
struct area {
	size_t address;
	size_t length;
};

/* The largest area of all parts. */
#define AREA_MAX 256

/* What the driver can change in a device, read from the emulator and not through the bus. */
struct settings {
	const struct area *areas;
	size_t area_count;
	int (*read)(const struct emul *emul, const struct area *area, uint8_t *bytes);
};

/* How far a conversion was when the driver last read the value. */
typedef void (*get_conversion_t)(const struct emul *emul, struct conversion *conversion);

struct scenario {
	const char *name;
	/* The emulator of the device. It also names the device itself. */
	const struct emul *emul;
	/* Leaves the driver and the device ready for the operation. Its transfers are not counted. */
	int (*prepare)(const struct emul *emul);
	/* The operation whose transfers are recorded and failed. */
	int (*operate)(const struct emul *emul);
	/* The value that the driver gives to an application now, in millionths of its unit. NULL: it has none. */
	int (*value)(const struct emul *emul, int64_t *micro);
	/* NULL: the device or its emulator has no conversion that a driver has to wait for. */
	get_conversion_t conversion;
	const struct settings *state;
	/* Where operate() and check() leave the bytes that they read. */
	const uint8_t *data;
	size_t data_length;
	/* What value() gives after the operation, when no transfer fails and the driver is right. */
	int64_t expected_micro;
	/* The bytes that the device then has in this area. A length of 0: the operation has to change nothing. */
	struct area expected_area;
	const uint8_t *expected_state;
	/* What data then has. NULL: the operation reads no bytes. */
	const uint8_t *expected_data;
	/*
	 * The operation puts the settings of the device back. After an error it is done again, and what
	 * state() gives in the end has to be the same as without a failed transfer.
	 */
	bool restores_state;
	/* What an application does after the operation: it gives the device another value and reads it. */
	int (*check)(const struct emul *emul);
	/* What check() returns, and what value() and data give after it, when the driver works. */
	int checked_result;
	int64_t checked_micro;
	const uint8_t *checked_data;
};

struct memory;

/*
 * Tries the driver without a failed transfer. Either it reads values that differ in sign, size, and fraction, or it
 * writes and reads ranges of a memory.
 */
struct normal_check {
	const char *name;
	const struct emul *emul;
	/* The smallest step of the device. A value that the driver reads may differ by this much. */
	int64_t step_micro;
	const int64_t *values_micro;
	size_t value_count;
	/* Gives the device a value, through the emulator and not through the bus. */
	int (*set)(const struct emul *emul, int64_t micro);
	/* Leaves a value from before in the register of the device. NULL: set() does so. */
	int (*leave)(const struct emul *emul, int64_t micro);
	/* Reads that value with the driver, as an application does. */
	int (*read)(const struct emul *emul, int64_t *micro);
	/* As for a scenario. */
	get_conversion_t conversion;
	const struct memory *memory;
	const struct area *ranges;
	size_t range_count;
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
extern const struct part mcp7940n_part;
extern const struct part at24_part;

#endif /* SCENARIO_H_ */
