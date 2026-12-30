/*
 * The emulator of a part with registers on I2C, for the definition of any such part. No timer runs: whoever looks at
 * the registers or changes them first brings them to the present.
 */

#include "part_emul.h"

#include <errno.h>
#include <string.h>

#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/__assert.h>
#include <zephyr/sys/byteorder.h>

static bool holds(struct part_condition condition, uint16_t value)
{
	return (value & condition.mask) == condition.value;
}

static void store_value(const struct emul *emul, int32_t steps)
{
	const struct part_definition *part = emul->cfg;
	struct part_emul_data *data = emul->data;

	data->registers[part->value_register] = (steps & BIT_MASK(part->value_bits)) << part->value_position;
}

static void bring_to_present(const struct emul *emul)
{
	const struct part_definition *part = emul->cfg;
	struct part_emul_data *data = emul->data;
	bool measured = holds(part->continuous, data->registers[part->mode_register]);

	if (data->conversion == CONVERSION_RUNNING && k_uptime_ticks() >= data->done_at_ticks) {
		data->conversion = CONVERSION_FINISHED;
		measured = true;
	}
	if (measured) {
		store_value(emul, data->outside);
	}
}

static int find(const struct part_definition *part, uint8_t address)
{
	for (size_t i = 0; i < part->register_count; i++) {
		if (part->registers[i].address == address) {
			return i;
		}
	}
	return -EIO;
}

/*
 * The data sheets do not say what a write to the mode does to a conversion that is running. Here it ends without a
 * result, so that no driver passes because of a guess.
 */
static void store(const struct emul *emul, size_t index, uint16_t value)
{
	const struct part_definition *part = emul->cfg;
	struct part_emul_data *data = emul->data;

	data->registers[index] = value;
	if (index == part->mode_register && data->conversion == CONVERSION_RUNNING) {
		data->conversion = CONVERSION_STOPPED;
	}
}

static int write_register(const struct emul *emul, size_t index, const uint8_t *bytes, size_t length)
{
	const struct part_definition *part = emul->cfg;
	struct part_emul_data *data = emul->data;
	uint16_t value;

	if (data->fail_writes || !part->registers[index].writable || length != part->registers[index].bytes) {
		return -EIO;
	}
	value = length == 1 ? bytes[0] : sys_get_be16(bytes);
	store(emul, index, value);
	data->write_count++;
	if (index == part->mode_register && holds(part->one_shot, value) && holds(part->start, value)) {
		data->conversion = CONVERSION_RUNNING;
		data->started_at_ticks = k_uptime_ticks();
		data->done_at_ticks = data->started_at_ticks + k_us_to_ticks_ceil64(part->conversion_us);
	}
	return 0;
}

/* A part that measures by itself always has a value of now, so its conversions do not matter. */
static void see_conversion(const struct emul *emul)
{
	const struct part_definition *part = emul->cfg;
	struct part_emul_data *data = emul->data;

	if (!holds(part->one_shot, data->registers[part->mode_register])) {
		data->seen = (struct conversion){.state = CONVERSION_UNKNOWN};
		return;
	}
	data->seen = (struct conversion){
		.state = data->conversion,
		.after_us = k_ticks_to_us_floor64(k_uptime_ticks() - data->started_at_ticks),
		.needs_us = part->conversion_us,
	};
}

static int read_register(const struct emul *emul, size_t index, uint8_t *bytes, size_t length)
{
	const struct part_definition *part = emul->cfg;
	const struct part_emul_data *data = emul->data;
	uint16_t value = data->registers[index] & ~part->registers[index].reads_zero;

	if (data->fail_reads || length != part->registers[index].bytes) {
		return -EIO;
	}
	if (length == 1) {
		bytes[0] = value;
	} else {
		sys_put_be16(value, bytes);
	}
	if (index == part->value_register) {
		see_conversion(emul);
	}
	return 0;
}

/* Puts the messages that write together, and returns how many they are, or an error if they are too long. */
static int gather(const struct i2c_msg *messages, int count, uint8_t *bytes, size_t size, size_t *length)
{
	int i;

	*length = 0;
	for (i = 0; i < count && (messages[i].flags & I2C_MSG_READ) == 0; i++) {
		if (*length + messages[i].len > size) {
			return -EIO;
		}
		memcpy(&bytes[*length], messages[i].buf, messages[i].len);
		*length += messages[i].len;
	}
	return i;
}

/* The first byte that is written chooses the register, also for the transfers after this one. */
static int transfer(const struct emul *emul, struct i2c_msg *messages, int count, int address)
{
	struct part_emul_data *data = emul->data;
	uint8_t written[1 + sizeof(uint16_t)];
	size_t length;
	int writes = gather(messages, count, written, sizeof(written), &length);
	int index;
	int result = 0;

	ARG_UNUSED(address);
	/* At most one message reads, and it is the last one. */
	if (writes < 0 || count - writes > 1) {
		return -EIO;
	}
	if (length > 0) {
		data->pointer = written[0];
	}
	index = find(emul->cfg, data->pointer);
	if (index < 0) {
		return index;
	}
	bring_to_present(emul);
	if (length > 1) {
		result = write_register(emul, index, &written[1], length - 1);
	}
	if (result == 0 && writes < count) {
		result = read_register(emul, index, messages[writes].buf, messages[writes].len);
	}
	return result;
}

const struct i2c_emul_api part_emul_api = {.transfer = transfer};

void part_emul_reset(const struct emul *emul)
{
	const struct part_definition *part = emul->cfg;
	struct part_emul_data *data = emul->data;

	memset(data, 0, sizeof(*data));
	data->conversion = CONVERSION_NONE;
	for (size_t i = 0; i < part->register_count; i++) {
		data->registers[i] = part->registers[i].reset;
	}
}

int part_emul_init(const struct emul *emul, const struct device *parent)
{
	ARG_UNUSED(parent);
	part_emul_reset(emul);
	return 0;
}

void part_emul_set_outside(const struct emul *emul, int32_t steps)
{
	struct part_emul_data *data = emul->data;

	/* A conversion that is over has measured the value before this one. */
	bring_to_present(emul);
	data->outside = steps;
	data->seen = (struct conversion){.state = CONVERSION_UNKNOWN};
	/* One that still runs measures the new value. */
	if (data->conversion != CONVERSION_RUNNING) {
		data->conversion = CONVERSION_NONE;
	}
}

void part_emul_leave_value(const struct emul *emul, int32_t steps)
{
	bring_to_present(emul);
	store_value(emul, steps);
}

void part_emul_get_conversion(const struct emul *emul, struct conversion *conversion)
{
	const struct part_emul_data *data = emul->data;

	*conversion = data->seen;
}

uint16_t part_emul_get_register(const struct emul *emul, uint8_t address)
{
	const struct part_emul_data *data = emul->data;
	int index = find(emul->cfg, address);

	__ASSERT(index >= 0, "The definition has no register 0x%02x", address);
	bring_to_present(emul);
	return data->registers[index];
}

void part_emul_set_register(const struct emul *emul, uint8_t address, uint16_t value)
{
	int index = find(emul->cfg, address);

	__ASSERT(index >= 0, "The definition has no register 0x%02x", address);
	bring_to_present(emul);
	store(emul, index, value);
}
