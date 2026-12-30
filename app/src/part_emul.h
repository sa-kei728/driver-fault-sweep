/* The emulator of a part with registers on I2C. The table with its definition comes from driver_fault_sweep/part.py. */

#ifndef PART_EMUL_H_
#define PART_EMUL_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/drivers/i2c_emul.h>
#include <zephyr/sys/util.h>

#include "conversion.h"

/* The generator refuses a definition with more registers. */
#define PART_MAX_REGISTERS 16

struct part_register {
	uint8_t address;
	uint8_t bytes;
	bool writable;
	uint16_t reset;
	/* These bits are 0 for the driver, whatever it has written. */
	uint16_t reads_zero;
};

/* The bits of the register of the mode in the mask have the value. */
struct part_condition {
	uint16_t mask;
	uint16_t value;
};

struct part_definition {
	const struct part_register *registers;
	size_t register_count;
	/* Where a conversion leaves its result. */
	size_t value_register;
	uint8_t value_position;
	uint8_t value_bits;
	size_t mode_register;
	struct part_condition continuous;
	struct part_condition one_shot;
	struct part_condition start;
	uint32_t conversion_us;
};

struct part_emul_data {
	uint16_t registers[PART_MAX_REGISTERS];
	uint8_t pointer;
	/* What the part would measure now, in steps of its register. */
	int32_t outside;
	/* The last conversion since the part got the value outside. */
	enum conversion_state conversion;
	int64_t started_at_ticks;
	int64_t done_at_ticks;
	/* What the driver saw of it when it last read the value. */
	struct conversion seen;
	uint32_t write_count;
	bool fail_reads;
	bool fail_writes;
};

void part_emul_reset(const struct emul *emul);
void part_emul_set_outside(const struct emul *emul, int32_t steps);

/* Leaves a value in the register, as from a conversion before the value outside changed. */
void part_emul_leave_value(const struct emul *emul, int32_t steps);

/* How far the conversion was when the driver last read the value, since the value outside was set. */
void part_emul_get_conversion(const struct emul *emul, struct conversion *conversion);

/* Past the bus. A read gives what was written last, also in the bits that are 0 for the driver. */
uint16_t part_emul_get_register(const struct emul *emul, uint8_t address);
void part_emul_set_register(const struct emul *emul, uint8_t address, uint16_t value);

int part_emul_init(const struct emul *emul, const struct device *parent);
extern const struct i2c_emul_api part_emul_api;

#define PART_EMUL_DEFINE_ONE(_instance, _definition)                                                                   \
	static struct part_emul_data part_emul_data_##_instance;                                                       \
	EMUL_DT_INST_DEFINE(_instance, part_emul_init, &part_emul_data_##_instance, &_definition, &part_emul_api, NULL)

/* One emulator for each device in the devicetree that has DT_DRV_COMPAT. */
#define PART_EMUL_DEFINE(_definition) DT_INST_FOREACH_STATUS_OKAY_VARGS(PART_EMUL_DEFINE_ONE, _definition)

#endif /* PART_EMUL_H_ */
