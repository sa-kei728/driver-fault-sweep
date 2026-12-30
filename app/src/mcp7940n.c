/* The memory and the registers of the clock MCP7940N. docs/requirements.md lists its scenarios and its normal check. */

#include <zephyr/drivers/bbram.h>
#include <zephyr/drivers/emul_bbram.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/i2c_emul.h>
#include <zephyr/sys/util.h>

#include "memory.h"
#include "scenario.h"

#define MCP7940N        EMUL_DT_GET(DT_NODELABEL(mcp7940n))
/* The driver has these numbers too, but in no header. The data sheet gives them. */
#define WEEKDAY         0x03
#define POWER_FAILED    BIT(4)
#define BATTERY_ENABLED BIT(3)
#define MEMORY          0x20
#define MEMORY_SIZE     64
/* The bits of the weekday register that the driver has no reason to change: the clock runs, on the third day. */
#define KEPT            0x03
/* A range inside the memory, away from both ends. */
#define OFFSET          13
#define LENGTH          4
#define FOUR(_byte)     {_byte(OFFSET), _byte(OFFSET + 1), _byte(OFFSET + 2), _byte(OFFSET + 3)}

static const struct memory memory = {
	.size = MEMORY_SIZE,
	.write = bbram_write,
	.read = bbram_read,
	.set = emul_bbram_backend_set_data,
};
static const struct area range = {.address = OFFSET, .length = LENGTH};
static const uint8_t second_bytes[] = FOUR(SECOND_BYTE);
static const uint8_t third_bytes[] = FOUR(THIRD_BYTE);
static uint8_t data[LENGTH];

/* The emulator has no other way to its registers than a transfer. This one goes to it directly, past the bus. */
static int transfer(const struct emul *emul, struct i2c_msg *messages, int count)
{
	return emul->bus.i2c->api->transfer(emul, messages, count, emul->bus.i2c->addr);
}

static int set_weekday(const struct emul *emul, uint8_t value)
{
	uint8_t bytes[] = {WEEKDAY, value};
	struct i2c_msg message = {.buf = bytes, .len = sizeof(bytes), .flags = I2C_MSG_WRITE | I2C_MSG_STOP};

	return transfer(emul, &message, 1);
}

static int read_state(const struct emul *emul, const struct area *area, uint8_t *bytes)
{
	uint8_t address = area->address;
	struct i2c_msg messages[] = {
		{.buf = &address, .len = 1, .flags = I2C_MSG_WRITE},
		{.buf = bytes, .len = 1, .flags = I2C_MSG_READ | I2C_MSG_RESTART | I2C_MSG_STOP},
	};

	if (area->address == MEMORY) {
		return emul_bbram_backend_get_data(emul, 0, area->length, bytes);
	}
	return transfer(emul, messages, ARRAY_SIZE(messages));
}

static const struct area areas[] = {
	{.address = WEEKDAY, .length = 1},
	{.address = MEMORY, .length = MEMORY_SIZE},
};
static const struct settings state = {.areas = areas, .area_count = ARRAY_SIZE(areas), .read = read_state};
static const uint8_t right_weekday[] = {KEPT | BATTERY_ENABLED};

static int prepare_weekday(const struct emul *emul, uint8_t value)
{
	int result = memory_prepare_write(emul, &memory);

	return result == 0 ? set_weekday(emul, value) : result;
}

static int prepare_invalid(const struct emul *emul)
{
	return prepare_weekday(emul, KEPT | BATTERY_ENABLED | POWER_FAILED);
}

static int prepare_standby_power(const struct emul *emul)
{
	return prepare_weekday(emul, KEPT);
}

static int check_invalid(const struct emul *emul)
{
	return bbram_check_invalid(emul->dev);
}

static int check_standby_power(const struct emul *emul)
{
	return bbram_check_standby_power(emul->dev);
}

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
	return bbram_write(emul->dev, OFFSET, LENGTH, second_bytes);
}

static int read_range(const struct emul *emul)
{
	return bbram_read(emul->dev, OFFSET, LENGTH, data);
}

static int check_range(const struct emul *emul)
{
	return memory_check(emul, &memory, &range, data);
}

static const struct scenario scenarios[] = {
	/*
	 * The driver finds the mark, removes it, and gives 0. Asked again, it finds no mark and gives 1. So the next
	 * thing that an application does is the same operation.
	 */
	{
		.name = "SC-9",
		.emul = MCP7940N,
		.prepare = prepare_invalid,
		.operate = check_invalid,
		.state = &state,
		.expected_area = {.address = WEEKDAY, .length = 1},
		.expected_state = right_weekday,
		.restores_state = true,
		.check = check_invalid,
		.checked_result = 1,
	},
	/* In the same way: the driver switches the battery on and gives 0, and gives 1 when it already was on. */
	{
		.name = "SC-10",
		.emul = MCP7940N,
		.prepare = prepare_standby_power,
		.operate = check_standby_power,
		.state = &state,
		.expected_area = {.address = WEEKDAY, .length = 1},
		.expected_state = right_weekday,
		.restores_state = true,
		.check = check_standby_power,
		.checked_result = 1,
	},
	{
		.name = "SC-11",
		.emul = MCP7940N,
		.prepare = prepare_write,
		.operate = write_range,
		.state = &state,
		.data = data,
		.data_length = LENGTH,
		.expected_area = {.address = MEMORY + OFFSET, .length = LENGTH},
		.expected_state = second_bytes,
		.restores_state = false,
		.check = check_range,
		.checked_data = third_bytes,
	},
	{
		.name = "SC-12",
		.emul = MCP7940N,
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

/* One byte at each end, some bytes between them, and all. The memory has no pages to cross. */
static const struct area ranges[] = {
	{.address = 0, .length = 1},
	{.address = OFFSET, .length = 20},
	{.address = MEMORY_SIZE - 1, .length = 1},
	{.address = 0, .length = MEMORY_SIZE},
};

static const struct normal_check checks[] = {
	{
		.name = "NC-4",
		.emul = MCP7940N,
		.memory = &memory,
		.ranges = ranges,
		.range_count = ARRAY_SIZE(ranges),
	},
};

const struct part mcp7940n_part = {
	.scenarios = scenarios,
	.scenario_count = ARRAY_SIZE(scenarios),
	.checks = checks,
	.check_count = ARRAY_SIZE(checks),
};
