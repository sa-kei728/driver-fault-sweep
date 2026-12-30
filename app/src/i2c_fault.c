#include "i2c_fault.h"

#include <errno.h>

#include <zephyr/arch/posix/posix_trace.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/i2c_emul.h>

static int failing_number;
static int count;
static i2c_fault_report_t report_transfer;

/* Which transfers fail. */
static bool selected(int number)
{
	return number == failing_number;
}

/* How they fail. The emulator does not see them, as if the device had not answered. */
static int fail(void)
{
	return -EIO;
}

static int pass(const struct emul *target, struct i2c_msg *msgs, int num_msgs, int addr)
{
	int result = target->bus.i2c->api->transfer(target, msgs, num_msgs, addr);

	if (result == -ENOSYS) {
		/* Zephyr takes this for "not handled here", and would call the emulator a second time. */
		posix_print_error_and_exit("The emulator of %s returned -ENOSYS\n", target->dev->name);
	}
	return result;
}

static struct i2c_fault_transfer describe(const struct i2c_msg *msgs, int num_msgs, int addr)
{
	struct i2c_fault_transfer transfer = {.address = addr, .first_byte = -1};

	for (int i = 0; i < num_msgs; i++) {
		transfer.read |= i2c_is_read_op(&msgs[i]);
		transfer.length += msgs[i].len;
	}
	if (num_msgs > 0 && !i2c_is_read_op(&msgs[0]) && msgs[0].len > 0) {
		transfer.first_byte = msgs[0].buf[0];
		transfer.length--;
	}
	return transfer;
}

static int transfer(const struct emul *target, struct i2c_msg *msgs, int num_msgs, int addr)
{
	struct i2c_fault_transfer record = describe(msgs, num_msgs, addr);

	record.number = ++count;
	record.result = selected(record.number) ? fail() : pass(target, msgs, num_msgs, addr);
	report_transfer(&record);
	return record.result;
}

static struct i2c_emul_api fault_api = {.transfer = transfer};

void i2c_fault_attach(const struct emul *target, int number, i2c_fault_report_t report)
{
	failing_number = number;
	count = 0;
	report_transfer = report;
	target->bus.i2c->mock_api = &fault_api;
}

void i2c_fault_detach(const struct emul *target)
{
	target->bus.i2c->mock_api = NULL;
}

int i2c_fault_bypass(const struct emul *target, struct i2c_msg *msgs, int num_msgs)
{
	return target->bus.i2c->api->transfer(target, msgs, num_msgs, target->bus.i2c->addr);
}

int i2c_fault_bypass_read(const struct emul *target, uint8_t address, uint8_t *bytes, uint32_t length)
{
	struct i2c_msg msgs[] = {
		{.buf = &address, .len = sizeof(address), .flags = I2C_MSG_WRITE},
		{.buf = bytes, .len = length, .flags = I2C_MSG_READ | I2C_MSG_RESTART | I2C_MSG_STOP},
	};

	return i2c_fault_bypass(target, msgs, ARRAY_SIZE(msgs));
}
