/* The memory AT24, an EEPROM. docs/requirements.md lists its scenarios and its normal check. */

#include <string.h>

#include <zephyr/drivers/eeprom.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/sys/util.h>

#include "i2c_fault.h"
#include "memory.h"
#include "scenario.h"

#define AT24        EMUL_DT_GET(DT_NODELABEL(at24))
#define MEMORY_SIZE DT_PROP(DT_NODELABEL(at24), size)
/* A range over three pages of 16 bytes: the end of the first, all of the second, and the start of the third. */
#define OFFSET      13
#define LENGTH      20

BUILD_ASSERT(MEMORY_SIZE <= AREA_MAX);

static const struct area range = {.address = OFFSET, .length = LENGTH};
static const uint8_t second_bytes[] = MEMORY_BYTES(SECOND_BYTE, OFFSET, LENGTH);
static const uint8_t third_bytes[] = MEMORY_BYTES(THIRD_BYTE, OFFSET, LENGTH);
static uint8_t data[LENGTH];

static int write_through_driver(const struct device *dev, size_t offset, size_t length, const uint8_t *bytes)
{
	return eeprom_write(dev, offset, bytes, length);
}

static int read_through_driver(const struct device *dev, size_t offset, size_t length, uint8_t *bytes)
{
	return eeprom_read(dev, offset, bytes, length);
}

/* The emulator takes more than one page at a time, which the device would not. */
static int set(const struct emul *emul, size_t offset, size_t length, const uint8_t *bytes)
{
	static uint8_t block[1 + MEMORY_SIZE];
	struct i2c_msg message = {.buf = block, .len = 1 + length, .flags = I2C_MSG_WRITE | I2C_MSG_STOP};

	block[0] = offset;
	memcpy(&block[1], bytes, length);
	return i2c_fault_bypass(emul, &message, 1);
}

static int read_state(const struct emul *emul, const struct area *area, uint8_t *bytes)
{
	return i2c_fault_bypass_read(emul, area->address, bytes, area->length);
}

static const struct memory memory = {
	.size = MEMORY_SIZE,
	.write = write_through_driver,
	.read = read_through_driver,
	.set = set,
};
static const struct area all = {.address = 0, .length = MEMORY_SIZE};
static const struct settings state = {.areas = &all, .area_count = 1, .read = read_state};

static int prepare_write(const struct emul *emul)
{
	return memory_prepare_write(emul, &memory);
}

static int prepare_read(const struct emul *emul)
{
	return memory_prepare_read(emul, &memory);
}

static int write_range(const struct emul *emul)
{
	return eeprom_write(emul->dev, OFFSET, second_bytes, LENGTH);
}

static int read_range(const struct emul *emul)
{
	return eeprom_read(emul->dev, OFFSET, data, LENGTH);
}

static int check_range(const struct emul *emul)
{
	return memory_check(emul, &memory, &range, data);
}

static const struct scenario scenarios[] = {
	{
		.name = "SC-13",
		.emul = AT24,
		.prepare = prepare_write,
		.operate = write_range,
		.state = &state,
		.data = data,
		.data_length = LENGTH,
		.expected_area = {.address = OFFSET, .length = LENGTH},
		.expected_state = second_bytes,
		.restores_state = false,
		.check = check_range,
		.checked_data = third_bytes,
	},
	{
		.name = "SC-14",
		.emul = AT24,
		.prepare = prepare_read,
		.operate = read_range,
		.state = &state,
		.data = data,
		.data_length = LENGTH,
		.expected_data = second_bytes,
		.restores_state = false,
		.check = check_range,
		.checked_data = third_bytes,
	},
};

/* One byte at each end, a range over three pages, and all. */
static const struct area ranges[] = {
	{.address = 0, .length = 1},
	{.address = OFFSET, .length = LENGTH},
	{.address = MEMORY_SIZE - 1, .length = 1},
	{.address = 0, .length = MEMORY_SIZE},
};

static const struct normal_check checks[] = {
	{
		.name = "NC-5",
		.emul = AT24,
		.memory = &memory,
		.ranges = ranges,
		.range_count = ARRAY_SIZE(ranges),
	},
};

const struct part at24_part = {
	.scenarios = scenarios,
	.scenario_count = ARRAY_SIZE(scenarios),
	.checks = checks,
	.check_count = ARRAY_SIZE(checks),
};
